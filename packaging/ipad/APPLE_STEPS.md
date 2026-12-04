# QuantiSheet for iPad: Apple portal steps (for Jon or Chief of Staff)

Nothing here costs money beyond the Apple Developer membership Jon already
has. Do these in the browser that is already signed in to Jon's Apple
Developer account (Team ID U92FU2PF24). Never paste certificates, keys or
passwords into chat.

Already done (from earlier CoS relays, not re-checked here):
- Explicit App ID `com.quantisheet.app` is registered.
- App Store Connect has an app record "QuantiSheet" (iOS/macOS 1.0,
  Prepare for Submission). Its bundle ID still needs confirming (step 4).
- App Store Connect Team API key "QuantiSheet Notary" (Developer role),
  saved as repo secrets `NOTARY_KEY_P8_BASE64`, `NOTARY_KEY_ID`,
  `NOTARY_ISSUER_ID`. The iPad workflow reuses it to upload to TestFlight.

## 1. Apple Distribution certificate (new, separate from Developer ID)

The Developer ID Application certificate only signs Mac apps sent outside
the App Store. TestFlight / App Store iPad builds need **Apple
Distribution**.

The certificate request is already made on the box:
- CSR: `/workspace/quantisheet-mac/signing/apple-distribution.csr`
  (subject CN=Jon Dougherty, email jondou6@hotmail.com, C=US; RSA 2048,
  self-signature verified)
- Private key: `/workspace/quantisheet-mac/signing/apple-distribution.key`
  (mode 600, stays on the box, never printed or committed)

Steps:
1. developer.apple.com > Certificates, IDs & Profiles > Certificates > "+".
2. Choose **Apple Distribution** > Continue.
3. Upload `apple-distribution.csr` > Continue > Download (`distribution.cer`).
4. On the box, build the .p12 from that .cer and the private key, e.g.
   `openssl x509 -in distribution.cer -inform DER -out dist.pem`
   `openssl pkcs12 -export -legacy -inkey apple-distribution.key -in dist.pem -out ios_dist.p12`
   (check the key and certificate modulus match, as CoS did for the Mac cert).
5. Save repo secrets on Jondou6/quantisheet-source:
   - `IOS_DIST_CERT_P12_BASE64` = base64 of `ios_dist.p12`
   - `IOS_DIST_CERT_PASSWORD` = the .p12 password (no trailing newline)

## 2. iOS App Store provisioning profile

1. Profiles > "+" > Distribution > **App Store Connect** > Continue.
2. App ID: **com.quantisheet.app** (explicit) > Continue.
3. Certificate: the Apple Distribution certificate from step 1 > Continue.
4. Name it e.g. `QuantiSheet iPad App Store` > Generate > Download.
5. Save repo secret `IOS_PROFILE_BASE64` = base64 of the
   `.mobileprovision` file.

The workflow reads the profile name from the file, so the name itself
doesn't need to be a secret. It checks the profile's application-identifier
ends in `.com.quantisheet.app`.

## 3. API key role for TestFlight

- **Uploading builds:** the existing "QuantiSheet Notary" key (Developer
  role, Team key) is enough. Apple lists Developer among the roles that can
  upload builds.
- **Managing testers:** adding external testers, tester groups or
  "What to Test" notes needs **App Manager** or **Admin**. Internal testers
  (people added as App Store Connect users with a role) can be added by an
  Admin/App Manager; builds reach internal testers automatically after
  Apple's processing, with no beta review.
- If Jon's iPad testers are not App Store Connect users, they are external
  testers: the first external build goes through a short beta review, and
  managing them needs App Manager/Admin. Easiest for a few known testers:
  add them as App Store Connect users (internal testing).

## 4. App Store Connect app record

- Use the existing "QuantiSheet" record **if its bundle ID is
  com.quantisheet.app**: App Store Connect > Apps > QuantiSheet > App
  Information > Bundle ID. (UNVERIFIED which bundle ID it uses.)
- If the record uses a different bundle ID, either create a new record for
  `com.quantisheet.app` (Apps > "+" > New App > platform iOS > bundle ID
  com.quantisheet.app) or change the iPad project to the record's bundle ID.
  A bundle ID can't be changed on a record after it is created.

### Bundle ID recommendation: reuse `com.quantisheet.app`
- It is already registered, and the Mac app uses it (`quantisheet.spec`
  `bundle_identifier="com.quantisheet.app"`). An App ID works for iOS and
  macOS, so one ID covers the Mac DMG, the Safari extension
  (`com.quantisheet.app.safari`) and the iPad app.
- A new ID (e.g. `com.quantisheet.ipad`) would need a new App ID, a new
  profile and a new App Store Connect record, with no benefit unless the
  existing record belongs to a different ID.
- Watch-out: the iPad app and a future Mac App Store build with the same
  bundle ID share one record (universal purchase). Fine here.

## 5. Version / build number scheme

- `MARKETING_VERSION` (CFBundleShortVersionString) = `1.1.60`, matching the
  bundled web build `1.1.60-w5m`. Bump it in `project.yml` when the bundled
  web build's version changes.
- `CURRENT_PROJECT_VERSION` (CFBundleVersion) = GitHub run number; on a
  re-run it becomes `<run number>.<attempt>`. Always increasing, unique per
  upload, as App Store Connect requires.

## 6. App Review risk notes (only for App Store release or external TestFlight)

**Guideline 4.2 Minimum Functionality:** Apple rejects apps that are "simply
a web site bundled as an app". A WKWebView wrapper is at risk if it only
shows the website. What helps here:
- **Bundled offline web build.** The whole web app (PDF.js + Pyodide,
  ~52 MB) ships inside the app and is served from `qs-app://app/`, so it
  works with no internet. This is the strongest argument that it isn't a
  website shortcut.
- **Native document handling.** QuantiSheet registers as a PDF viewer, so a
  PDF in Mail > Share / "Open in" opens straight in QuantiSheet (Jon's
  need). Web apps and PWAs can't appear there.
- **Native export.** Files the web app saves go to the iPad share sheet
  (Save to Files, AirDrop, Mail, Print).
- **Native menu command.** Cmd-O / iPad menu bar "Open PDF…".
- Possible later additions: Apple Pencil drawing (PencilKit) for markups,
  Files app integration, Shortcuts.

**Other review points:**
- 2.5.2 (downloading code): Pyodide downloads numpy/OpenCV wheels only from
  the bundled files, not from a CDN (the web build serves them itself).
  Keep it that way.
- 5.1.1 privacy: the app has no accounts server calls of its own; add a
  privacy policy URL to the record before App Store release.
- Encryption: `ITSAppUsesNonExemptEncryption` = false (no custom crypto).
- The Mac DMG (Developer ID) is not affected by App Review at all.
