# QuantiSheet in the Mac App Store

The Mac App Store copy is the same program as the direct-download Mac
app, built by `.github/workflows/macos-appstore.yml` with the App Sandbox
on. The direct-download build (`macos-build.yml`, Developer ID, notarized
DMG) is unchanged.

## What is different in the App Store copy

| Area | Direct download | Mac App Store copy |
| --- | --- | --- |
| Sandbox | Off | On (required) |
| Files | Anything the user can open | Only what the person picks in Open/Save, drops, or opens from the Finder. Each one is kept as a security-scoped bookmark (`app/macstore.py`), so recent files, linked Excel sheets and project folders still open after a restart |
| Safe saves | Temp file beside the file, then swap | Temp file in the app's container, then swap (or copy over, across disks) (`app/safeio.py`) |
| `.bak` before an in-place save | Beside the file | In QuantiSheet's own data folder, `backups/` |
| Updates | Own update check (team copy) | Off: the App Store updates it |
| OCR (Tesseract) and PDF/A via Ghostscript | Uses Homebrew's copy if installed | Off, with a plain message. App Review doesn't allow running programs from outside the app. Follow-up: bundle Tesseract inside the app |
| Safari extension | Included | Left out for the first version (needs a second App ID and profile). Can be added later |
| Chrome/Edge/Brave native-messaging host | Can be installed | Not installed (the sandbox can't write other apps' folders) |
| Settings and data | `~/.quantisheet` | `~/Library/Containers/com.quantisheet.app/Data/.quantisheet` (a fresh start: settings from the direct-download copy are not carried over) |

Entitlements: `packaging/macos/appstore/QuantiSheet.entitlements`
(sandbox, outgoing and incoming network, user-picked files read/write,
app-scoped bookmarks, Downloads read/write, printing). No App Group until
the Safari extension is added. No temporary exceptions.

Info.plist: `ITSAppUsesNonExemptEncryption = NO` (HTTPS, digital
signatures and PDF passwords only, all standard encryption), build number
(`CFBundleVersion`) = the workflow run number, so every upload is higher.

## How the build is tested without Apple certificates

Every run signs a copy ad hoc with the same sandbox entitlements and runs
the smoke test inside the sandbox. Besides the usual checks (libraries,
main window, open a drawing, the separate drawing process, auto rooms,
Generate Set) it checks that the sandbox is really on and enforced,
settings and safe saves work, bookmarks can be made and resolved, the
local server can listen, HTTPS goes out, and no outside program or own
update check is used. The sandbox refusals macOS logged are saved in
the run's logs (`sandbox-denials.txt`).

What CI cannot test, for chief on a real Mac: opening and saving PDFs in
Documents, Desktop, iCloud Drive and a USB drive; reopening a recent file
and a linked Excel sheet after quitting; drag-and-drop from the Finder;
the phone web app over Wi-Fi; printing.

## What Roger does in his Apple developer account (once)

The iPhone/iPad app already uses the bundle ID `com.quantisheet.app`, team
U92FU2PF24, an Apple Distribution certificate (`IOS_DIST_CERT_*` secrets)
and an App Store Connect API key (`NOTARY_KEY_*`). The Mac App Store
build reuses all of those. New:

1. **Mac Installer Distribution certificate** (developer.apple.com >
   Certificates > + > "Mac Installer Distribution"). Export it from
   Keychain Access as a .p12 with a password.
2. **Mac App Store provisioning profile** (Profiles > + > Distribution >
   "Mac App Store Connect"), App ID `com.quantisheet.app`, the Apple
   Distribution certificate. Download the `.provisionprofile`. If the App
   ID doesn't have the **App Groups** capability with
   `U92FU2PF24.com.quantisheet`, turn it on first (Identifiers).
3. **App Store Connect**: on the QuantiSheet app, add the **macOS**
   platform (Add Platform). Same app record, same bundle ID.
4. **GitHub secrets** on `Jondou6/quantisheet-source` (Settings > Secrets
   and variables > Actions): `MAS_INSTALLER_CERT_P12_BASE64` (the .p12,
   base64: `base64 -i file.p12 | pbcopy`), `MAS_INSTALLER_CERT_PASSWORD`,
   `MAS_PROVISION_PROFILE_BASE64` (the profile, base64).

Then: run the workflow by hand (Actions > Mac App Store build > Run
workflow), first with the upload box unticked (it signs, builds the .pkg
and asks App Store Connect to validate it), then ticked to upload.
Uploading does not submit for review; submitting is a separate click in
App Store Connect, after chief has tested the build.

## Source (AGPL-3.0)

Each run prints the source tag for its build
(`v<version>-macstore.<run>`); chief pushes it as for the other builds.
