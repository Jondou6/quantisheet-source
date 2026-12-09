# Amazon Appstore submission: QuantiSheet 1.1.62

Everything Amazon's Developer Console asks for, in the order it asks.
Nothing here is submitted by the build; a person (or chief) does each step.
Checked against Amazon's pages on 9 Dec 2026:
https://developer.amazon.com/docs/app-submission/understanding-submission
https://developer.amazon.com/docs/app-submission/add-store-listing-information.html

## 0. Before submitting
- The signed APK has been tried on a real Android device, and if at all
  possible on a Fire tablet (Fire OS uses Amazon's web view, not Google's;
  the app has never run on one).
- The source tag for the build is pushed (AGPL-3.0; the About box links to
  it): for build 11, `v1.1.62-android.11` at commit 73e69b7 (tag pushed).

## 1. Account
- https://developer.amazon.com/ : a free Amazon developer account.
- Developer / company name: **Allstate Services LLC** (one word "Allstate",
  South Carolina). Use the company's details, not a personal profile.
- Free app, so the payment and tax interviews can say "no monetization";
  Amazon may still ask for the company's tax identity.

## 2. New app
- Android app. Title: **QuantiSheet**. Default language: English (US).
- Category: Productivity (or Business > Document tools, whichever the
  console offers). Customer support: the support address and
  https://quantisheet.com/ .

## 3. Upload the app file
- File: `app-release.apk` from the Android build's artifact
  "QuantiSheet-android" (build 11: 53,731,762 bytes, SHA-256
  fdde5d176cd58dcd0d7979e3a964cb204443f3af18030fffe2b1130617fc42ce).
- Amazon warns that the file is over 50 MB. It is a warning; the limit is
  2.5 GB. Continue.
- Amazon removes our signature and signs with its own key for the account.
  An Amazon copy therefore cannot be updated by the direct-download APK or
  the other way round; users pick one source.
- "Apply Amazon DRM?": **No** (free, open-source app).
- Devices: leave Fire tablets and non-Amazon Android devices on. Turn
  **Fire TV off** (touch app, not built for a remote).
- Export compliance: the app has no network access and no encryption of
  its own beyond PDF password protection (standard AES/RC4 from the PDF
  specification). Answer the questions truthfully on that basis.

## 4. Target audience and content
- Not directed at children. Audience: adults (a work tool).
- Content rating questionnaire: None / No to every item (no violence,
  no user-shared content, no location, no purchases, no ads, no account).
- Privacy: collects no data, shares no data (the app has no INTERNET
  permission). Privacy policy URL: https://quantisheet.com/privacy.html
  (check that this page is live before submitting).

## 5. Store listing (text is also in ../listing.json)
- Display title: QuantiSheet
- Short description: Construction takeoff and PDF editing on your plans.
  Works offline, with no account.
- Long description: `fullDescription` in ../listing.json (under 4,000
  characters, plain text).
- Product feature bullets (3 to 5):
  - Measure lengths, areas and counts on plan PDFs
  - Edit PDFs: text, white-out, redact, shapes, pages
  - Fill in forms and sign with your finger
  - Works offline: no account, no ads, no permissions
  - Free software (GNU AGPL-3.0)
- Keywords: takeoff, construction, estimating, PDF editor, plans,
  blueprint, measure, markup, contractor, sign

## 6. Pictures (this folder)
- Small icon 114 x 114: `icon-114.png`
- Large icon 512 x 512: `icon-512.png`
- Screenshots, 3 to 10, in Amazon's allowed sizes: `screenshots/`
  - `tablet10/` 2560 x 1600 (four)
  - `tablet7/` 1200 x 1920 (four)
  - `phone/` 1080 x 1920 (four)
  Suggested ten: all of tablet10, tablet7 1 to 3, phone 1 to 3.
- Promotional image 1024 x 500 (optional): `feature-graphic-1024x500.png`
- The screenshots are drawn by Chromium from the app's own bundled web
  build at Android screen sizes with a made-up plan; they are not device
  captures. Redo with `node tools/store_shots.js OUT amazon`.

## 7. Testing instructions for Amazon's reviewer
`reviewNotes` in ../listing.json. No login, no test account.

## 8. Submit
Review usually takes a few days. Price: free, all countries.
