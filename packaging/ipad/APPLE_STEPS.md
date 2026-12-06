# QuantiSheet for iPhone and iPad: Apple portal steps (for Jon or Chief of Staff)

Nothing here costs money beyond the Apple Developer membership Jon already
has. Do these in the browser that is already signed in to Jon's Apple
Developer account (Team ID U92FU2PF24). Never paste certificates, keys or
passwords into chat.

Already done (from earlier CoS relays; not re-checked against the Apple
portal in this session):
- Explicit App ID `com.quantisheet.app` is registered.
- App Store Connect has an app record "QuantiSheet" (iOS/macOS). CoS
  reported on Dec 4 that ASC app 6843014092 uses bundle ID
  `com.quantisheet.app`.
- Apple Distribution certificate and the App Store profile
  `QuantiSheet iPad App Store` (ID 42V9CVRBQQ) for App ID
  `U92FU2PF24.com.quantisheet.app` are in the repo secrets
  `IOS_DIST_CERT_P12_BASE64`, `IOS_DIST_CERT_PASSWORD`, `IOS_PROFILE_BASE64`.
- App Store Connect Team API key "QuantiSheet Notary" (Developer role),
  saved as `NOTARY_KEY_P8_BASE64`, `NOTARY_KEY_ID`, `NOTARY_ISSUER_ID`.
  The iOS workflow reuses it to upload to TestFlight.

## 1. Apple Distribution certificate

Already created (see above). The Developer ID Application certificate
only signs Mac apps sent outside the App Store. TestFlight / App Store
iOS builds need **Apple Distribution**. The CSR and private key stay on
the box at `/workspace/quantisheet-mac/signing/apple-distribution.*`
(key mode 600, never printed or committed).

## 2. iOS App Store provisioning profile — no new profile for iPhone

The existing profile `QuantiSheet iPad App Store` is an App Store Connect
distribution profile for App ID `com.quantisheet.app`. App Store profiles
are bound to an App ID (and the distribution certificate), not to a
device family. The same profile signs a universal iPhone+iPad binary.
INFERRED from Apple's provisioning-profile documentation; CoS can confirm
in the profile's details that it is type "App Store" for that App ID, with
no device list (App Store profiles have none).

No new certificate, no new App ID, and no new profile are needed just
because the app now also runs on iPhone. The profile's name can stay
"QuantiSheet iPad App Store"; renaming it is optional and cosmetic.

The workflow reads the profile name from the file and checks that the
application-identifier ends in `.com.quantisheet.app`.

## 3. API key role for TestFlight

- **Uploading builds:** the existing "QuantiSheet Notary" key (Developer
  role, Team key) is enough. Apple lists Developer among the roles that can
  upload builds.
- **Managing testers:** adding external testers, tester groups or
  "What to Test" notes needs **App Manager** or **Admin**. Internal testers
  (people added as App Store Connect users with a role) can be added by an
  Admin/App Manager; builds reach internal testers automatically after
  Apple's processing, with no beta review. That includes iPhone testers
  once a universal build is in TestFlight — they install TestFlight on the
  iPhone and use the same build.
- If testers are not App Store Connect users, they are external testers:
  the first external build goes through a short beta review. Easiest for a
  few known testers: add them as App Store Connect users (internal testing).

## 4. App Store Connect app record

- Use the existing "QuantiSheet" record (ASC 6843014092,
  `com.quantisheet.app`, per CoS on Dec 4).
- In App Store Connect > the iOS app > App Information (or the version's
  Pricing / Availability / device listing, depending on the current UI),
  confirm iPhone is included and not "iPad only". If the record was first
  set up as iPad-only, turn on iPhone before submitting that version
  (UNVERIFIED what the record is set to today). A universal binary upload
  is usually enough for TestFlight; the store listing is what needs the
  device family to include iPhone.

### Bundle ID recommendation: keep `com.quantisheet.app`
- Already registered, used by the Mac app, the Safari extension prefix,
  and this iOS app. One App ID covers iPhone and iPad.
- Do not create `com.quantisheet.iphone`. A second ID would need a new
  record, a new profile, and would split TestFlight.

## 5. Version / build number scheme

- `MARKETING_VERSION` (CFBundleShortVersionString) = `1.1.60`, matching the
  bundled web build `1.1.60-w5m`. Bump it in `project.yml` when the bundled
  web build's version changes. The universal-device change does not need a
  marketing-version bump.
- `CURRENT_PROJECT_VERSION` (CFBundleVersion) = GitHub run number; on a
  re-run it becomes `<run number>.<attempt>`. Always increasing, unique per
  upload, as App Store Connect requires. No manual bump is needed in
  `project.yml` — the next CI run on this branch gets a new run number.

## 6. What Jon or CoS must still do for iPhone (App Store / TestFlight)

For **internal TestFlight** (the next signed CI upload):
- Nothing new in the Apple portal is required for iPhone, once the
  existing secrets are in place. Testers install TestFlight on the iPhone
  and use the same build. (UNVERIFIED until that upload succeeds.)

For **App Store release** (not needed to start TestFlight):
- **iPhone screenshots** are required for the store listing when the app
  supports iPhone. Current required sizes change; in App Store Connect
  open the iOS version and add whatever iPhone slots it shows (typically a
  6.9" or similar super-retina size, and often a second size). iPad
  screenshots are also required if you list iPad. TestFlight does not
  need screenshots.
- A privacy policy URL on the record, before release.
- Confirm the version's supported devices include iPhone and iPad.

## 7. App Review risk notes (only for App Store release or external TestFlight)

**Guideline 4.2 Minimum Functionality:** Apple rejects apps that are "simply
a web site bundled as an app". A WKWebView wrapper is at risk if it only
shows the website. What helps here:
- **Bundled offline web build.** The whole web app (PDF.js + Pyodide,
  ~52 MB) ships inside the app and is served from `qs-app://app/`, so it
  works with no internet. This is the strongest argument that it isn't a
  website shortcut.
- **Native document handling.** QuantiSheet registers as a PDF viewer, so a
  PDF in Mail > Share / "Open in" opens straight in QuantiSheet on iPhone
  and iPad (Jon's need). Web apps and PWAs can't appear there.
- **Native export.** Files the web app saves go to the system share sheet
  (Save to Files, AirDrop, Mail, Print).
- **Native menu command.** Cmd-O / hardware keyboard "Open PDF…".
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
