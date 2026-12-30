# quantisheet.com: ContractorCounter comparison and a license question (Dec 28, 2026)

**Dec 29: already live, and the live site has moved on since (the Terms page, and /app/ out of the sitemap). Don't upload this folder or the zip again.** `site/sitemap.xml` here has /app/ removed, and `build.py` drops /app/ from any sitemap it writes; the zip still has the Dec 28 sitemap with /app/ in it.

Upload everything in `site/` (or the zip) to the root of quantisheet.com, keeping the folders. Leave `_worker.js`, `/app/`, `/help/` and everything else alone. No new CSS, images or scripts: the new page reuses css/site.css, css/compare.css and img/ files already on the site, and has no inline scripts or styles.

New page (1):
- `vs-contractorcounter.html`: QuantiSheet and ContractorCounter side by side. Every ContractorCounter fact is from its own pricing page, home page and terms of service, checked Dec 28, 2026, and linked in the table.

Changed pages (23), copied from the live site on Dec 28 at about 1:50 PM Eastern, with only these additions:
- the Guides row of the footer gets a "QuantiSheet vs ContractorCounter" link (all 11 guide pages, home, privacy, terms, donate, and the 12 /tools/ pages);
- index.html: a new question at the end of Questions, "Can my company use it without license worries?" (plain-English AGPL-3.0), and the link in the Guides line under the downloads.
- sitemap.xml: the new page added; home page lastmod is Dec 28.

If any live copy changed since then, re-run on a fresh copy instead of uploading over it:

    python3 -I build.py LIVE_COPY_DIR OUT_DIR

Already live, so not rebuilt: bluebeam-alternative.html, planswift-alternative.html and fill-pdf-bid-form-from-excel.html (the page about filling owner bid forms from Excel). /bluebeam-alternative and /planswift-alternative already answer without the .html. If you want /excel-to-pdf-bid-form too, send it to /fill-pdf-bid-form-from-excel.html with a 301 in the worker rather than a second copy of the page.

Changed from your brief, on purpose:
- "Cloud-only" is not on the page. ContractorCounter runs in the browser and keeps content with its hosting providers, which the page says; its pages say nothing about offline use, so the table says "Not stated".
- The license answer says redistribution carries obligations too (pass on the license and source, changed or not), because the AGPL says so. Using it in the office, on any number of PCs, for paid work, carries none.
- Mac stays "coming soon" everywhere, as on the live site.

After upload: check https://quantisheet.com/vs-contractorcounter.html opens with the comparison table, then resubmit https://quantisheet.com/sitemap.xml in Google Search Console and Bing Webmaster Tools.
