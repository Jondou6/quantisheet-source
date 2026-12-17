# QuantiSheet Help Center (quantisheet.com/help/)

`site/` is the whole Help Center, ready to upload: plain HTML, one
stylesheet, one search script and the screenshots. No inline scripts or
styles, nothing from another site, no cookies or analytics, so the site's
strict security policy serves it unchanged.

## Deploy (chief)

Upload every file in `site/` to the site's bucket under `help/`, keeping
the folder layout (`help/index.html`, `help/img/01-open-and-set-scale.jpg`,
...). The pages use the site's own `/img/mark.png` and link to `/` and
`/app/`.

The worker must serve `help/index.html` for `/help/` and `/help`
(a directory address has no object of its own in R2). Every other page is
addressed by its full name (`/help/measure.html`).

Size: about 1.4 MB, well inside R2's free tier.

## Edit

The words live in `tools/build_help_center.py` (`PAGES`,
`GETTING_STARTED`), so the pages and the search index never disagree.
After an edit:

    python tools/build_help_center.py

`tests/test_help_center.py` fails if `site/` is not what the script makes,
if a workflow page has no screenshot, or if a link is broken.

## Screenshots

`src/img/` holds them. They were taken from the real web build
(`tools/build_web_app.py`) in Chromium at 1440 x 900, 2x, on the made-up
practice drawing and the made-up files of `tools/web_test/*_made_up.py`;
the bid form one is the made-up Metropolitan bid form screenshot from the
Bid Form from Excel work. Nothing in them is a real job.

## Linked from

- Desktop (Windows, Linux, Mac when it ships): Help > Online Help Center,
  and Online Help on the Help ribbon tab.
- quantisheet.com/app: Help Center on the first screen, in the >> menu and
  in More on a phone. The iPhone, iPad and Android apps run the same page
  offline from the device and keep the built-in Features & How-To Guide
  instead (they have no site to link to).
