"""quantisheet.com, Dec 28 2026: ContractorCounter comparison page,
a plain-English license question on the home page, sitemap and footer links.

Usage: python3 -I build.py LIVE_COPY_DIR OUT_DIR
LIVE_COPY_DIR is a copy of the live site; OUT_DIR gets only new and changed files.
"""
import os
import re
import sys

SRC, OUT = sys.argv[1], sys.argv[2]
TODAY = "2026-12-28"
NEW = "vs-contractorcounter.html"


def read(name):
    with open(os.path.join(SRC, name), encoding="utf-8") as f:
        return f.read()


def write(name, text):
    path = os.path.join(OUT, name)
    os.makedirs(os.path.dirname(path) or OUT, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def once(text, old, new):
    assert text.count(old) == 1, (old[:60], text.count(old))
    return text.replace(old, new)


# ------------------------------------------------------------- the new page
TITLE = "QuantiSheet vs ContractorCounter: Free Offline Takeoff and Estimating"
DESC = ("QuantiSheet and ContractorCounter side by side: price, exports, AI "
        "credits, offline use and what happens when you stop paying. "
        "QuantiSheet is free, with no subscription and no account.")
CC = "https://www.contractorcounter.com/"
CCP = "https://www.contractorcounter.com/pricing"
CCT = "https://www.contractorcounter.com/legal#tos"

FAQ = [
    ("Is QuantiSheet really free?",
     "Yes. QuantiSheet is free, with no subscription, no paid plans and no "
     "account. Saving and exporting cost nothing. It is open source under the "
     "GNU AGPL-3.0 license."),
    ("Do I need AI credits for takeoff in QuantiSheet?",
     "No. Automatic room takeoff and AI Takeoff run on your own computer, so "
     "there is nothing to top up. The optional AI text helpers use a local "
     "Ollama model by default, or your own key for an online AI if you choose "
     "to connect one."),
    ("What happens to my files if I stop using QuantiSheet?",
     "Nothing. Your takeoff, estimate and markups are saved inside your own "
     "PDF files on your own computer, and they open in any PDF program."),
    ("Does QuantiSheet work offline?",
     "Yes. The Windows, Linux, Android, iPhone and iPad versions work with no "
     "internet connection. Weather, aerial maps, Dropbox and DocuSign only go "
     "online when you start them."),
    ("Which devices does it run on?",
     "Windows from the Microsoft Store, iPhone and iPad from the App Store (no "
     "AI features), Android as a direct APK download, Linux as an AppImage or "
     ".deb, and the web app in any modern browser, Mac included. The Mac App "
     "Store version is coming soon."),
]


def faq_ld():
    import json
    return json.dumps({
        "@context": "https://schema.org", "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a}}
                       for q, a in FAQ]}, indent=2)


def faq_html():
    import html as h
    return "".join(
        '      <details class="faq">\n'
        f"        <summary>{h.escape(q)}</summary>\n"
        f'        <div class="a"><p>{h.escape(a)}</p></div>\n'
        "      </details>\n" for q, a in FAQ)


ROWS = [
    ("Price",
     "$0. No subscription, no paid tier",
     f'Pro: US$1 a week per person, billed US$4 every 4 weeks, or US$39 a '
     f'year. Lifetime: US$78 once, one user (<a href="{CCP}">pricing</a>, as '
     f'of Dec 2026)'),
    ("Saving and exporting",
     "Free. Save to PDF, and export to Excel, Word, CSV and a proposal PDF",
     f'The free preview can upload, mark up and measure, but saved '
     f'workspaces, exports, sharing and AI need a paid plan. A preview stays '
     f'open for up to 4 hours of idle time (<a href="{CCP}">pricing</a>, as of '
     f'Dec 2026)'),
    ("AI",
     "No credits or meters. Automatic room takeoff and AI Takeoff run on your "
     "PC, and you review each result. Optional AI text helpers use a local "
     "model, or your own key",
     f'The AI agent is pay-per-use on every paid plan, Lifetime included. '
     f'Each account starts with US$2 of credit; top-ups are US$5, US$10 or '
     f'US$20. Manual markup, Symbol Count, one-click takeoff and the Rate '
     f'Library use no credits (<a href="{CCT}">terms</a> and '
     f'<a href="{CCP}">pricing</a>, as of Dec 2026)'),
    ("If you stop paying",
     "Nothing changes. There is nothing to cancel, and your work is in your "
     "own PDF files",
     f'The workspace becomes view-only until a plan is bought again. Content '
     f'is not deleted (<a href="{CCT}">terms</a>, as of Dec 2026)'),
    ("Where your files are kept",
     "On your device. No account, and nothing is uploaded",
     f'In the browser, with content stored with its infrastructure providers '
     f'and synced between devices (<a href="{CCT}">terms</a>, as of Dec 2026)'),
    ("Works offline",
     "Yes, on Windows, Linux, Android, iPhone and iPad",
     "Not stated on the vendor's pages"),
    ("Cost database",
     "Built in. A starter cost book, plus location factors for every state, "
     "DC and 365 metro areas from public BEA and BLS data, all editable",
     f'A Rate Library you fill by importing your own CSV or Excel price book, '
     f'with built-in assemblies for 16 trades (<a href="{CC}">home page</a>, '
     f'as of Dec 2026)'),
    ("PDF editing, redaction and OCR",
     "Included. Edit text, organize pages, forms and signing, redaction that "
     "is checked, and OCR built in",
     "Markup tools and vector PDF export. Editing, redaction and OCR are not "
     "listed"),
    ("Bid Prep, bid leveling and bid form fill",
     "Included. Bid Prep reads the bid documents, bid leveling compares "
     "subcontractor bids by trade, and Bid Form Fill fills an owner's PDF bid "
     "form from your Excel estimate",
     "Branded quotes. Bid leveling and bid form fill are not listed"),
    ("Devices",
     "Windows, web, iPhone, iPad, Android and Linux. Mac App Store coming soon",
     f'In the browser on Windows, Mac and iPad, plus an iPhone and iPad app '
     f'(<a href="{CC}">home page</a>, as of Dec 2026)'),
]


def table():
    rows = "".join(
        "          <tr>\n"
        f'            <th scope="row">{f}</th>\n'
        f'            <td class="qs-us">{us}</td>\n'
        f"            <td>{them}</td>\n"
        "          </tr>\n" for f, us, them in ROWS)
    return f'''  <section class="qs-compare band" id="compare" aria-labelledby="qs-compare-title">
  <div class="wrap">
    <h2 id="qs-compare-title">QuantiSheet and ContractorCounter, side by side</h2>
    <p class="qs-sub">From each vendor's own pages. QuantiSheet is free, with no subscription and no paid tier.</p>
    <p class="qs-hint">Swipe sideways to see all columns.</p>
    <div class="qs-scroll" tabindex="0" role="region" aria-label="Comparison table, scroll sideways on small screens">
      <table>
        <thead>
          <tr>
            <th scope="col">Feature</th>
            <th scope="col" class="qs-us">QuantiSheet</th>
            <th scope="col">ContractorCounter</th>
          </tr>
        </thead>
        <tbody>
{rows}        </tbody>
      </table>
    </div>
    <p class="qs-note">ContractorCounter's prices, plans and terms are from its own pricing page, home page and terms of service, checked Dec 28, 2026. Prices are U.S. list prices and can change. "Not stated" and "not listed" mean the vendor's pages did not say.</p>
    <p class="qs-note">ContractorCounter is a trademark of its owner. Used for identification only; no affiliation or endorsement.</p>
  </div>
</section>
'''


PROSE = '''  <section class="band band-ash">
    <div class="wrap prose">
      <h2>The short version</h2>
      <p>ContractorCounter is a low-cost, browser-based takeoff and quoting tool. QuantiSheet costs nothing at all: saving, exporting and automatic takeoff are free, your files stay on your own computer, and it works offline. It is open source under the GNU AGPL-3.0 license.</p>
      <h2>Saving and exporting are free</h2>
      <p>In ContractorCounter's free preview you can upload, mark up and measure, but saving a workspace, exporting, sharing and AI need a paid plan. In QuantiSheet, File &gt; Save keeps your takeoff and estimate inside the PDF, and you can export to Excel, Word or CSV, or make a proposal PDF, all for $0.</p>
      <h2>No AI credits to top up</h2>
      <p>ContractorCounter's AI agent is pay-per-use on every paid plan. QuantiSheet's automatic room takeoff and AI Takeoff run on your own PC, so there is no meter. Each AI result is drawn dashed until you accept it, and only accepted items reach your totals.</p>
      <figure><img src="img/measure-1200.jpg" width="1200" height="706" loading="lazy" alt="QuantiSheet measuring length and area on a practice drawing"><figcaption>Length, area and count, with totals by group. Practice drawings.</figcaption></figure>
      <h2>Your work never becomes view-only</h2>
      <p>When a ContractorCounter plan lapses, the workspace becomes view-only until you buy a plan again. QuantiSheet has no plan to lapse. The takeoff, estimate and markups live in your own PDF files, and they open in any PDF program.</p>
      <h2>A worked example</h2>
      <p>A small tenant fit-out: 1,840 sq ft of carpet tile, 312 linear feet of base and 26 light fixtures. In QuantiSheet you set the scale, let automatic takeoff trace the rooms, check each result, and price the quantities from the cost book with the location factor for your metro area. Add overhead, profit and bond, then make the proposal PDF and, if the owner sent a PDF bid form, fill it from your Excel estimate with Bid Form Fill. Nothing in those steps needs an account, a plan or a credit.</p>
      <figure><img src="img/project-1200.jpg" width="1200" height="706" loading="lazy" alt="QuantiSheet with a practice plan set open"><figcaption>A practice plan set open in QuantiSheet.</figcaption></figure>
      <h2>More than takeoff</h2>
      <p>QuantiSheet is also a full PDF editor: edit text, organize pages, build and fill forms, sign, redact (the content is removed and checked) and run OCR, with nothing extra to install. Bid Prep reads the bid documents, and bid leveling compares subcontractor bids by trade with a math check on each.</p>
      <h2>Where ContractorCounter may suit you better</h2>
      <p>ContractorCounter keeps shared team workspaces in sync between devices, and runs in a browser on a Mac today. QuantiSheet's web app also runs in a Mac's browser, but the Mac App Store version is still coming soon, and the iPhone and iPad app has no AI features. If your team depends on a particular feature, try the QuantiSheet web app on one of your own sets first.</p>
    </div>
  </section>
'''


def new_page():
    t = read("bluebeam-alternative.html")
    head, rest = t.split("<script type=\"application/ld+json\">", 1)
    _, rest = rest.split("</script>", 1)
    old_title = re.search(r"<title>(.*?)</title>", head).group(1)
    old_desc = re.search(r'<meta name="description" content="(.*?)">', head).group(1)
    import html as h
    head = head.replace(old_title, h.escape(TITLE, quote=False)).replace(old_desc, h.escape(DESC))
    head = head.replace("bluebeam-alternative.html", NEW)
    assert "Bluebeam" not in head, head
    pre, main_and_after = rest.split('<main id="content" class="page">', 1)
    _, after = main_and_after.split("</main>", 1)
    overview = re.search(r'  <section class="band" id="overview">.*?</section>\n',
                         main_and_after, re.S).group(0)
    overview = once(overview, "Free Bluebeam alternative</p>",
                    "QuantiSheet vs ContractorCounter</p>")
    overview = once(overview,
                    "<h1>A Free Bluebeam Revu Alternative for Construction PDFs</h1>",
                    "<h1>QuantiSheet vs ContractorCounter: Free, Offline, No Credits</h1>")
    overview = re.sub(r'<p class="lede">.*?</p>',
                      '<p class="lede">Takeoff, estimating and PDF editing with $0 saves '
                      'and exports, no AI credit meter, and files that stay on your own '
                      'computer. No subscription and no account.</p>', overview, count=1, flags=re.S)
    tail = re.search(r'  <section class="band">\n    <div class="wrap section-head">\n'
                     r'      <p><a class="textlink" href="index.html">.*?</section>\n',
                     main_and_after, re.S).group(0)
    faq = ('  <section class="band band-ash" id="faq">\n    <div class="wrap">\n'
           "      <h2>Questions</h2>\n" + faq_html() + "    </div>\n  </section>\n")
    page = (head + '<script type="application/ld+json">\n' + faq_ld() + "\n</script>"
            + pre + '<main id="content" class="page">\n' + overview + PROSE
            + table() + "\n" + faq + tail + "</main>" + after)
    return page


# ------------------------------------------------------ links on every page
def add_guide_link(page):
    for pre in ("/", ""):
        old = f'      <a href="{pre}planswift-alternative.html">Free PlanSwift alternative</a>\n'
        if old in page:
            return once(page, old, old +
                        f'      <a href="{pre}{NEW}">QuantiSheet vs ContractorCounter</a>\n')
    raise AssertionError("no Guides row")


LICENSE_Q = '''      <details class="faq">
        <summary>Can my company use it without license worries?</summary>
        <div class="a"><p>Yes. Installing QuantiSheet on every computer in your office and using it for paid work carries no obligations under the GNU AGPL-3.0, and the takeoffs, estimates and PDFs you make are yours. The license's conditions apply only if you give copies of QuantiSheet to other people, changed or not (pass on the license and the source code with them), or change the program and let others use your changed version over a network (offer them your changed source). This is a plain summary, not legal advice; the <a href="https://www.gnu.org/licenses/agpl-3.0.html">license text</a> governs.</p></div>
      </details>
'''


def home(page):
    anchor = '      <div class="faq-end"></div>\n'
    page = once(page, anchor, LICENSE_Q + anchor)
    old = (' · <a href="planswift-alternative.html">Free PlanSwift alternative</a>')
    if old in page:
        page = once(page, old, old + f' · <a href="{NEW}">QuantiSheet vs ContractorCounter</a>')
    return page


def sitemap(text):
    # Dec 29 (chief): /app/ is noindex, nofollow, so it's not in the sitemap
    text = re.sub(r"  <url>\n    <loc>https://quantisheet\.com/app/</loc>\n"
                  r"(?:    <[^\n]*\n)*?  </url>\n", "", text)
    old = ("  <url>\n    <loc>https://quantisheet.com/planswift-alternative.html</loc>\n"
           "    <lastmod>2026-12-21</lastmod>\n  </url>\n")
    new = old + (f"  <url>\n    <loc>https://quantisheet.com/{NEW}</loc>\n"
                 f"    <lastmod>{TODAY}</lastmod>\n  </url>\n")
    text = once(text, old, new)
    return once(text, "<loc>https://quantisheet.com/</loc>\n    <lastmod>2026-12-21</lastmod>",
                f"<loc>https://quantisheet.com/</loc>\n    <lastmod>{TODAY}</lastmod>")


def main():
    os.makedirs(OUT, exist_ok=True)
    changed = []
    for root, _, files in os.walk(SRC):
        for fn in files:
            if not fn.endswith(".html"):
                continue
            rel = os.path.relpath(os.path.join(root, fn), SRC)
            page = read(rel)
            if 'aria-label="Guides"' not in page:
                continue
            new = add_guide_link(page)
            if rel == "index.html":
                new = home(new)
            write(rel, new)
            changed.append(rel)
    np = add_guide_link(new_page())
    write(NEW, np)
    write("sitemap.xml", sitemap(read("sitemap.xml")))
    print("new:", NEW)
    print("changed:", len(changed), *sorted(changed), "sitemap.xml", sep="\n  ")


main()
