# Error-report receiver (Cloudflare)

`error-reports-worker.js` receives QuantiSheet's automatic error reports
(app/errorreports.py; team copy only, off until a tester turns it on).

Set-up, once, in the Cloudflare account that has quantisheet.com:

1. R2 > Create bucket: `quantisheet-error-reports` (private; no public
   access, no r2.dev URL).
2. Workers & Pages > Create > Worker, named `quantisheet-error-reports`;
   paste `error-reports-worker.js` and deploy.
3. The Worker's Settings > Bindings > Add > R2 bucket: variable name
   `REPORTS`, bucket `quantisheet-error-reports`.
4. The Worker's Settings > Domains & Routes > Add > Custom domain:
   `reports.quantisheet.com`.
5. Check: `curl -i -X POST https://reports.quantisheet.com/v1/report -H
   "Content-Type: application/json" -H "X-QuantiSheet-Report: 1" -d
   "{\"app\":\"quantisheet\",\"version\":\"0.0.0\",\"report\":\"made-up
   test\"}"` answers `204`, and the object appears under `reports/<day>/`
   in the bucket.

Reading reports: R2 > quantisheet-error-reports > reports/. Nothing is
served back by the Worker. Stored per report: the time received, the
QuantiSheet version and the scrubbed report text. No IP address.

# Team updates, private (Cloudflare)

`team-updates-worker.js` serves the team (tester) copy's update files -
the signed `version.json` and the installer - from a private bucket, only
to a request carrying a team build's stamp (the build PC's signature,
checked with the public key that ships in every copy). Anything else gets
404. From 1.1.58 the program asks `https://updates.quantisheet.com`
(`app/updatecheck.py`); copies before 1.1.58 still use the old public
folder, which `tools/r2_release.py` keeps up to date while
`private/legacy_update_base.txt` (build PC only) names it.

Set-up, once, in the Cloudflare account that has quantisheet.com:

1. R2 > Create bucket: `quantisheet-team-updates` (private; no public
   access, no r2.dev URL).
2. Workers & Pages > Create > Worker, named `quantisheet-team-updates`;
   paste `team-updates-worker.js` and deploy (or `npx wrangler deploy -c
   wrangler-team-updates.toml` from this folder).
3. The Worker's Settings > Bindings > Add > R2 bucket: variable name
   `TEAM`, bucket `quantisheet-team-updates`.
4. Settings > Variables > Add: `BETA_PUBKEY` = the text of
   `app/data/beta_pubkey.txt` (the public half; not a secret).
5. Settings > Domains & Routes > Add > Custom domain:
   `updates.quantisheet.com`.
6. R2 > Manage API tokens: give the upload token Object Read & Write on
   `quantisheet-team-updates` too (kept with `tools/r2_release.py setup`).
7. Check: `curl -i https://updates.quantisheet.com/team/version.json`
   answers `404` (no stamp). `node test_team_updates.mjs` here tests the
   Worker's rules with a made-up key.

Moving the team: release 1.1.58 with `tool r2_release release`, which
puts it in both places (the old folder's copy points old copies at the
old folder, the private one at updates.quantisheet.com). Once every tester
is on 1.1.58 or later, delete `private/legacy_update_base.txt` and stop
publishing to the old folder; removing the old folder's files is a
separate step for Jon to approve.

# Review relay: guests outside the office (Cloudflare, Free plan)

`review-relay-worker.js` lets people who are not on the office network -
another company, a job site, a phone on mobile data - join a live review
from a browser. It is what Live Collaboration > **Share with people outside
the office** uses on Windows, Mac and Linux, and what **Review with others**
uses in the web version (iPhone, iPad, Android, the website). The guests'
page is QuantiSheet's own (`app/collab/web/index.html`), published with the
Worker.

It runs on the Workers **Free plan**: one SQLite-backed Durable Object per
review room (the only kind the Free plan has), no R2, no KV, nothing that
bills. A review is only passed between the people in the room, over
`wss://`; the Worker keeps no copy of the PDF or the markups. While a room
is open it holds a salted hash of the room key from the invite link, and
deletes it when the last person leaves.

Set-up, once, in the Cloudflare account that has quantisheet.com (no paid
plan needed):

1. From this folder: `npx wrangler deploy -c wrangler-review.toml`. It
   creates the Worker `quantisheet-review`, its Durable Object class
   `ReviewRoom`, uploads the guests' page and adds the custom domain
   `review.quantisheet.com` (a DNS record in the quantisheet.com zone).
   The dashboard's paste-in editor can't make the Durable Object, so this
   one needs Wrangler.
2. Check: `curl https://review.quantisheet.com/healthz` answers `ok`, and
   `https://review.quantisheet.com/` shows the QuantiSheet join page.
3. Try a review: in QuantiSheet open a made-up PDF, Tools > Live
   Collaboration > Share with people outside the office, and open the link
   on a phone that is on mobile data, not the office Wi-Fi.

`node test_review_relay.mjs` here tests the Worker's rules with made-up
sockets. `REVIEW_URL=http://127.0.0.1:8799 node
../tools/web_test/review_run.js DIR` plays a whole review in real browsers
against `npx wrangler dev -c wrangler-review.toml --port 8799`.

What the Free plan allows each day (Cloudflare's Durable Objects pricing
page, read Dec 10 2026; the day ends at midnight UTC):

| Limit | What it means for reviews |
|---|---|
| 100,000 Worker requests | Each person joining, and each load of the join page, is one. |
| 100,000 Durable Object requests | 20 received messages count as one, so about 2 million markups and pointer moves. |
| 13,000 GB-seconds | About 28 hours of rooms with people active in them, added up over all reviews. A room nobody is drawing in costs nothing. |

Past a limit Cloudflare refuses new work until the next day: people in a
review are disconnected and Share says the server can't be reached. It
never bills on the Free plan. If the team outgrows it, the Workers Paid
plan ($5 a month when this was written) lifts all three; nothing in the
code changes.

The Free plan also allows 10 ms of processor time per message. The Worker
is written for that: QuantiSheet sends a PDF through it in 1 MB parts and
the Worker passes each part on without parsing it. This was tried in
Cloudflare's local runtime (`wrangler dev`), which does not enforce the
10 ms; the first deployment should be tried once with a big set (30 MB or
more) and three guests. If Cloudflare's log shows "Exceeded CPU Time
Limits", make `SMALL_PART` smaller in `app/collab/relaycore.py` and `PART`
in `web_app/web-review.js`.

Who can use it: anyone can join a room they have the link for; only a
QuantiSheet copy that is sharing opens one, and only with the long random
room name and key Share makes. To also require a token for opening rooms,
set the `OPEN_TOKEN` variable (it would have to be given to every copy that
shares, so it is off by default). A company that wants its own server can
deploy this Worker in its own Cloudflare account and name it in
QuantiSheet's settings file (`"review_server": "https://review.example.com"`).

E-signature requests, project files and punch items are NOT on this Worker:
they need storage that outlasts a session (`server/`, a hosted relay).
