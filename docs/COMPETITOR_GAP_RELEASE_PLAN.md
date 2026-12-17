# QuantiSheet competitor gap release: phased plan

Dec 16, 2026. For chief and Jon. Repo `Jondou6/pdfstudio-construction`, built on
the project's development branch, one small PR per step, merged when
finished (Jon, Dec 9). No tags, deploys, store submissions or spending without
Jon's yes. No licensed data shipped. Existing encryption kept (DPAPI /
Keychain / Secret Service on the desktop, QuantiLink's encryption at rest,
salted room keys on the review relay).

Every feature goes to Windows, Linux, Mac (when it ships), the web build and
the iPhone, iPad and Android apps unless a platform can't do it; each phase
below says where it can't.

Order: the buyer-test P0 list (owned by the "Fix web app bugs from buyer
test" thread) goes first; these phases start alongside it and do not touch the
same files where avoidable.

## What already exists (so the effort is smaller than it sounds)

- Takeoff accuracy: `tools/truth_*.py` (rooms, walls, doors, items, layers),
  `app/autotakeoff_review.py` (a review queue), confidence values in
  `aitakeoff.py`, `autocount.py`, `autotakeoff.py`.
- Cost data: `app/estimating/supplier_prices.py` (supplier price lists, with
  column matching), `app/pm/productivity.py`, Regional Cost Database, cost
  books, Live Supplier Prices (ABC Supply).
- Collaboration: the review relay on Cloudflare (`cloudflare/review-relay-worker.js`,
  one Durable Object per room, free plan, keeps nothing after a review ends),
  the project hub (`app/collab/hub.py`: files with versions, RFIs, punch, daily
  logs), no-login bid invitation links with open tracking, prequal approval
  steps, the Leveling Board.
- Field: `web-field.js` (punch pins with photos and voice notes on phone and
  web, inside the PDF, nothing uploaded), Sync Folder for device-to-desktop.
- QuantiLink: `app/quantilink.py` (Send with QuantiLink: upload + share link)
  and QuantiLink's own contract test (`tests/quantisheet.test.js`).

## QuantiLink: state and how QuantiSheet connects

Checked Dec 16: the code is intact. It is not in `Desktop\QuantiLink`; the
copy on Jon's PC is in his `quantilink-outlook-test` folder (last
changed Dec 1-2). Its own test suite: 980 of 981 checks pass. The one failure
is an eDiscovery export test that opens a file whose name has a curly
apostrophe ("Bob Viewer's files") in a Linux VM; it looks like a filename
encoding issue in the test run, not damage. QuantiLink is not on GitHub
(search found no repo); it should be put in a private repo before we build on
it (Jon's yes needed to create one).

What QuantiLink is: one Node.js 22 server, no dependencies, SQLite + files on
disk with encryption at rest, per-space and per-user permissions, share links
(`/s/<token>`), client portal, forms, e-sign, audit chain, desktop sync,
Outlook add-in, passkeys/SSO. It is **not** a Cloudflare Worker: it needs a
machine with a disk.

How they connect (recommended, $0):

1. QuantiLink runs on a machine Jon controls (the office PC or a small Linux
   box). A free Cloudflare Tunnel puts it at e.g. `files.quantisheet.com`
   with no open ports. Cloudflare free tier covers the tunnel.
2. QuantiSheet talks to it over the API it already uses (Bearer key, `/api/rpc`,
   `/api/upload`, `createShare`), extended with: open a project space, list
   and download files (File > Open from QuantiLink), save back as a new
   version (never overwrite, as Copies & Cloud already does), and sync a job
   folder (QuantiLink's `sync.js` protocol, which Sync Folder can use as one
   more back end).
3. Hosted project sessions keep their state in QuantiLink (the project space
   is the session), so they survive the host leaving. The review relay stays
   the live channel (cursors, markups in flight) and loads the latest
   version from QuantiLink when a room opens.
4. The no-login sub planroom = a QuantiLink portal share of the bid documents
   folder (per-folder permission, expiry, audit trail of who opened and
   downloaded what). The online bid form posts the sub's prices to a
   QuantiLink form; QuantiSheet's Leveling Board reads the form answers.
5. The embeddable prequal form = a QuantiLink form with an embed snippet;
   answers land in the Company Directory's prequal records.

Alternative B (not recommended now): port QuantiLink's rules (`core.js` is
already shared with its browser demo) to Workers + D1 + R2 + Durable Objects.
Free tier limits: 100,000 requests/day, 10 ms CPU per request, 128 MB memory;
Durable Objects 5 GB SQLite, 100k rows written/day; R2 10 GB. PDF watermark
stamping, content search indexing, OCR and virus checks do not fit in 10 ms
CPU, so B needs **Workers Paid ($5/month, cancelled Dec 3)** or those features
dropped. Effort 4-6 weeks. **Needs Jon's decision.**

## Phases

Rough effort is focused build days (one engineer), including tests.

### Phase 1: AI takeoff accuracy benchmark (3-6 days; most of it exists)

Correction (Dec 16, after reading the code): the per-set harness already
exists. `tools/aiken_eval.py` runs AI Takeoff headless on a copy of a set and
scores it against the human takeoff workbook with an explicit map
(`tools/aiken_map.json`, `tools/colleton_map.json`): per group human qty, AI
qty, error %, FOUND / FLAGGED / MISSED. Confidence is already on AI lines
(`aitakeoff.REVIEW_BELOW` sends low ones to review instead of totals), on
counted symbols (`autocount`: high band pre-accepted, review band shown to a
person) and on Auto Takeoff candidates (`autotakeoff_review`, lowest first).

1. Done in this phase's first PR: `tools/takeoff_bench.py` scores every set
   together (found / flagged / missed, within 2 % and 5 %, median and mean
   error %), lists the biggest misses to fix first, and shows each number's
   change against a saved baseline. Its output stays on the PC.
2. Run it on Jon's PC, where the sets are (chief or a Remote Control
   session): `python tools/takeoff_bench.py --run --save-baseline`.
3. Fix the biggest misses it lists, one PR per fix, each with its benchmark
   delta. Known from the buyer test: small-symbol over-count (downlights);
   tighten the symbol match and raise the count review band if the bench
   agrees. (2-4 days, iterative, needs the sets)
4. A third set: Aiken and Colleton have human takeoffs and maps. A third
   (Dillon, in Jon's `qs-takeoff-dillon` folder, has no human takeoff yet)
   needs a hand takeoff and a map.
- Platforms: the bench is a desktop/CI tool. Automatic and AI takeoff run on
  Windows, Linux and Mac; the web, iPhone, iPad and Android versions don't
  run them (that code stays out of the public web files) but show the
  review flags of items made on a computer.

### Phase 2: Cost data importers (6-9 days)

1. Column-mapping wizard: pick a CSV/Excel file, QuantiSheet guesses the
   columns (description, unit, material/labor/equipment cost, labor hours,
   crew, code, date), you correct them, Save Mapping. Saved mappings are
   reused when the same layout comes again. Builds on
   `supplier_prices.py`'s matching. (2-3 days)
2. Importers on that wizard: licensed cost-guide CSV/Excel exports (the user's own
   licensed export; MasterFormat code, unit, bare costs, crew, labor hours,
   city cost index), NECA labor units (the user's own copy typed or exported
   to a sheet; normal/difficult/very difficult columns), supplier price files
   (any distributor's quote or price sheet). (2-3 days)
3. Labor productivity rates: units per hour by crew, with **price date and
   source on every line** (file, sheet, row, imported on), shown in the
   estimate and carried into the Excel export; stale prices flagged (older
   than a set number of days). (2-3 days)
- No licensed data ships: we provide importers and made-up test files only.
- Platforms: all. The importers are pure Python, so the web build runs them
  in Pyodide (files picked on the device, nothing uploaded).

### Phase 3: Hosted collaboration and sub portal on QuantiLink (12-18 days)

0. Put QuantiLink in a private GitHub repo (Jon's yes) and add it to this
   project. (0.5 day)
1. QuantiSheet <-> QuantiLink: open from, save as new version to, and sync a
   job with a QuantiLink space; the key stays DPAPI/Keychain-encrypted as
   now. (3-4 days)
2. Persistent sessions that survive the host leaving: the room's latest PDF
   and markup log are saved to the QuantiLink space (or, without QuantiLink,
   to the review relay's Durable Object, encrypted in the browser with the
   room key so Cloudflare holds only ciphertext; free tier: 5 GB, expire
   after 30 days idle). (3-4 days)
3. No-login sub planroom: invite from the user's own email (a mailto: or
   Outlook/Gmail draft with the link; no QuantiSheet mail server), portal
   link per bidder with expiry and download audit, addenda pushed to the same
   link. (2-3 days)
4. Online bid-form pricing that feeds leveling: the sub fills the trade's bid
   form in the browser; answers come back to the Leveling Board with the
   sub, time and form version. (3-4 days)
5. Embeddable prequal form builder (fields, required documents, embed
   snippet) and bid-form templates per trade (electrical, plumbing, HVAC,
   concrete, drywall, sitework to start). (2-3 days)
- Platforms: desktop has all of it. The web/iPhone/iPad/Android apps get
  open/save/sync with QuantiLink and the planroom/bid-form pages (they are
  web pages); building the prequal form and templates stays on the desktop
  first, like Project Center.
- Costs: $0 with Alternative A (self-hosted QuantiLink + free Tunnel +
  free Workers/DO/R2). Needs: a machine that stays on for QuantiLink, and a
  DNS name under quantisheet.com for it (chief, Cloudflare account).

### Phase 4: Field mode on phones (6-9 days)

1. Offline: the field page caches itself (service worker, as the collab
   phone page already does) and queues changes while offline. (1-2 days)
2. Daily log on the phone (weather, crew counts, work done, delays, photos,
   voice notes), next to the existing punch list and photo/voice pins.
   (2 days)
3. Sync to the desktop project: through Sync Folder (no server) or
   QuantiLink once Phase 3 lands; per-item merge, conflicts kept, never
   overwrite. (2-3 days)
4. AI on mobile with the user's own key: Ask the Project summaries, punch
   item wording, daily log clean-up, sent straight from the device to the
   provider the user picked (the default cloud AI). The key is kept encrypted
   on the device (WebCrypto, non-extractable key in IndexedDB; iOS/Android
   apps use the Keychain/Keystore through the app). Needs the provider's
   host in the /app/ security policy (chief updates app-csp.txt). (2 days)
- Platforms: iPhone, iPad, Android and the web; the desktop already has
  daily logs and AI.

## What needs Jon's decision

1. QuantiLink hosting: A) self-hosted on a machine he owns + free Tunnel
   ($0, recommended) or B) port to Cloudflare, which needs Workers Paid
   ($5/month) for the heavy features.
2. Creating a private GitHub repo for QuantiLink.
3. The third benchmark set and its hand takeoff (Aiken and Colleton are
   ready).
4. AI on mobile: which providers to offer (each needs its host in the app's
   security policy). The user pays their own provider; QuantiSheet pays
   nothing.
5. A DNS name for QuantiLink (chief can do it in the Cloudflare account).

Nothing in Phases 1, 2 and 4 costs money. Phase 3 is $0 under option A.

## Merged so far

- PR 160: Help Center at /help/ (Getting Started + 10 workflow pages with
  screenshots, search, OCR built in with no Tesseract) linked from the desktop
  Help menu and the web app; web start screen shows Mac as coming soon.
  Deploy steps for the Help Center: `help_center/README.md`.
