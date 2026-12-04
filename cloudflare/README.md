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
