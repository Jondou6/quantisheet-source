# Getting the Android app to people

One build serves every route below: the signed release APK
(`QuantiSheet-android` artifact of the Android build) and, for Google Play,
the signed bundle (.aab) from the same run. Listing text is in
`store/listing.json`; the icon is `store/icon-512.png`.

Nothing here is done by the build: every upload and every account step is
a person's.

## The signing key (do this once, before any store)
Android only lets an app be updated by a build signed with the same key.
Whoever holds the key controls the app, so it is the owner's to make and
keep, with a backup somewhere safe. If it is lost, the direct-install and
Amazon/F-Droid-style copies can never be updated again (Google Play can
replace a lost *upload* key, because Google holds the real signing key
there).

    keytool -genkeypair -v -keystore quantisheet-upload.jks -alias quantisheet \
      -keyalg RSA -keysize 4096 -validity 10000

Then, as repository secrets on Jondou6/quantisheet-source:

    ANDROID_UPLOAD_KEYSTORE_BASE64     the .jks file, base64
    ANDROID_UPLOAD_KEYSTORE_PASSWORD
    ANDROID_UPLOAD_KEY_ALIAS           quantisheet
    ANDROID_UPLOAD_KEY_PASSWORD        (leave out if the same as the keystore's)

With those set, the Android build signs the release APK and the bundle.
Without them it still builds, unsigned.

## Decided (Dec 9, 2026)
- Google Play and the Amazon Appstore: personal developer accounts in the
  owner's name. If a company is ever needed: Allstate Services LLC (South
  Carolina); it has no D-U-N-S number on file.
- So Google Play needs the closed test first: 12 testers opted in for 14
  days in a row. Each tester needs a Google account and an Android device,
  and must stay opted in for the whole 14 days.
- Package name `com.quantisheet.app`.
- The signing key is made and kept by the owner on his own PC.
- The first store build waits for the web build that fixes the phone edit
  bar; 1.1.60-w6p is not shipped as it is.

## Google Play
1. A Google Play developer account (one-time US$25, identity check). An
   **organization** account (needs the company's D-U-N-S number) can
   publish straight away. A **personal** account made after 13 Nov 2023
   must first run a closed test with at least 12 testers opted in for 14
   days in a row before Google allows a production release.
2. Create the app: name QuantiSheet, package `com.quantisheet.app` (it can
   never be changed afterwards), free, an app (not a game).
3. Play App Signing: let Google make the app signing key; the key above is
   the upload key.
4. Upload the .aab to Internal testing first.
5. Store listing from `store/listing.json`; pictures: phone, 7-inch and
   10-inch tablet screenshots, the 512 px icon and the 1024 x 500 feature
   graphic.
6. App content: privacy policy URL, Data safety (no data collected or
   shared; the app has no INTERNET permission), ads (none), content rating
   questionnaire, target audience (18+), news app (no), government app (no).
7. Then closed test (personal account) or production.

Google Play's copy is signed by Google's key, the direct-install APK by
ours. A person can't update one with the other; switching means
uninstalling first.

## Direct install (GrapheneOS and anyone without the Play Store)
The signed release APK installs as it is (Settings allows "install unknown
apps" for the browser or file manager used). GrapheneOS users can check it
with the SHA-256 in `SHA256.txt` and the signing certificate's fingerprint
(`apksigner verify --print-certs`). Publish the APK and the fingerprint
together, for example as a release on Jondou6/quantisheet-source beside
the source tag.

Not yet tested on a GrapheneOS device. The estimating, redaction and bid
tools run on WebAssembly; GrapheneOS can switch the web view's JIT off per
app, in which case they run in an interpreter and will be slower.

## Amazon Appstore (Fire tablets)
- An Amazon developer account (free).
- Upload the same release APK. Amazon removes our signature and signs the
  app with its own key for the account, so the Amazon copy is a third
  signature (same switching rule as above).
- Amazon suggests apps stay at or under 50 MB and warns above that; the
  APK is a little over (the web build with Pyodide is 52 MB before
  compression). A warning, not a refusal.
- Listing text is under `"amazon"` in `store/listing.json`; the same
  screenshots and icon work (Amazon also wants a 114 px icon; scale the
  512 px one).
- Fire OS is older Android under the hood (Fire OS 8 = Android 11). The
  app needs Android 8.0+, and its web view is Amazon's, not Google's:
  **not tested on a Fire tablet**, so try the APK on one before submitting.

## F-Droid
The main F-Droid repository builds every app itself from source and takes
binaries only from a short list of places (Debian, Maven Central, PyPI
wheels...). QuantiSheet's web build carries Pyodide and PyMuPDF compiled to
WebAssembly, fetched as files from quantisheet.com; F-Droid would have to
build those from source too, which is a large job on their side and ours.
So the main repository is not a quick listing.

Two routes that work with the APK as built:
- **Our own F-Droid repository** (a folder of files on quantisheet.com made
  with `fdroid update`): people add the address once in the F-Droid app
  and get updates from it. Entirely in our hands.
- **IzzyOnDroid** (a well-known third-party F-Droid repository that takes
  developers' own signed APKs from GitHub releases): the app qualifies on
  licence and on having no trackers, but their limit is about 30 MB per
  APK and ours is larger, so it would need them to grant an exception.
