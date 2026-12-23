"""Write installer/policy/QuantiSheet.admx and en-US/QuantiSheet.adml from
app/policy.py's SETTINGS (run after adding a setting; tests/test_it_policy
checks they agree)."""
import os
import sys
from xml.sax.saxutils import escape as e

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from app import extnames as X          # noqa: E402 - after the path
from app import policy as pol          # noqa: E402

S = pol.SETTINGS


def _and(items):
    items = list(items)
    return ", ".join(items[:-1]) + " and " + items[-1] if len(items) > 1 \
        else "".join(items)
GROUPS = [("Licensing", "Licensing and sign-in",
           ["LicenseKey", "AcceptAgreement", "SkipEmailSignIn",
            "DontAddPrinter"]),
          ("Shared", "Shared data and servers",
           ["PriceDatabasePath", "RelayURL", "RelayToken", "CloudHost", "AIHost",
            "LogDirectory"]),
          ("Internet", "Internet and AI features",
           ["OfflineMode", "DisableAerial", "DisableWeather",
            "DisableRateLookup", "DisableSignatureService", "DisableDropbox",
            "DisableGCPortal", "DisableModelCloud",
            "DisableTeamChat",
            "DisablePackageStatus", "DisableErrorReports",
            "DisableUsageStats", "DisableBrowserAddon", "DropboxAppKey",
            "DisableQuantiLink",
            "DisableAccountingLinks", "DisableCloudDrives",
            "OneDriveClientId", "GoogleDriveClientId",
            "QuantiLinkURL", "QuantiLinkKey", "DisableAI",
            "DisableCloudAI",
            "DisableUpdateCheck"])]
EXPLAIN = {
    "DisableCloudAI": "Turns off Review > AI Connection > Cloud AI and > "
    "Another AI service, where a user can send the AI features' prompts "
    "(which carry document text) to an online AI service with their own key "
    f"instead of the local model: Cloud AI ({X.CLOUD_AI_HOST}), or a "
    "service they pick such as " + ", ".join(X.preset_hosts()) + " "
    "or any https address. Both are off until a user turns them on. An AI "
    "program on the PC itself (localhost) stays allowed. OfflineMode turns "
    "the online services off too; DisableAI turns all of it off.",
    "DisableUpdateCheck": "Turns off the once-a-day update check. The team "
    "copy downloads one small signed file from the team update host (see "
    "IT_DEPLOYMENT.md), sends no user data, and installs an update only when "
    "the user clicks Update now. The Microsoft Store copy asks the Microsoft "
    "Store on this PC whether an update is waiting and shows a reminder; the "
    "Store does the download and install. Help > Check for Updates Now still "
    "works when the user picks it.",
    "DisableDropbox": "Turns off File > Open from Dropbox and Save to "
    "Dropbox. These contact www.dropbox.com, api.dropboxapi.com and "
    "content.dropboxapi.com, only when a user runs them.",
    "DisableGCPortal": "Turns off Project > GC Portal Link and Send to "
    "GC Portal on RFIs and pay applications. These contact "
    f"{_and(X.GC_PORTAL_HOSTS[:2])} (a sandbox: "
    f"{_and(X.GC_PORTAL_HOSTS[2:])}), only after a user signs in and only "
    "when they send. It also turns off Project Center > GC Portal Sign-In "
    "and Sync, which reads a project's RFIs and Submittals with the same "
    "sign-in and writes nothing.",
    "DisableModelCloud": "Turns off Project > Model Cloud Link and "
    "Send to Model Cloud on RFIs, submittals and pay applications. These "
    f"contact {X.MODEL_CLOUD_HOSTS[0]} and the Model Cloud's file storage "
    "(Amazon S3 addresses Model Cloud gives for each upload), only after a "
    "user signs in and only when they send. Signing in answers "
    "http://localhost:8642/aps/callback on the PC itself for a moment.",
    "DisableTeamChat": "Turns off Project > Team Chat, which posts job "
    "updates (RFIs, submittals, punch items, daily logs, change events, bid "
    "results, addenda and a morning summary) to Chat A, Chat B or "
    "Chat C channels through incoming webhooks a user pastes in. It "
    f"contacts {_and(X.CHAT_HOSTS)}, only after a user sets "
    "a channel up. Nothing is sent before that.",
    "DropboxAppKey": "The App key of the company's Dropbox app "
    "(dropbox.com/developers/apps, Scoped access, Full Dropbox, permissions "
    "files.metadata.read, files.content.read and files.content.write, "
    "redirect URI http://127.0.0.1:53917/). Users then only sign in. The App "
    "secret is not needed and must not be entered anywhere.",
    "LicenseKey": "Enter the beta license key issued to your company. Every "
    "user of the computer is licensed with it and isn't asked for a key. A "
    "valid key a user entered themselves still wins.",
    "AcceptAgreement": "No longer used: QuantiSheet 1.0.0 and later have no "
    "agreement page. Kept so an existing setting does no harm.",
    "SkipEmailSignIn": "Enable on company-managed computers so users aren't "
    "asked for their work email the first time they start QuantiSheet.",
    "PriceDatabasePath": "Location of the shared price database, normally a "
    "UNC path such as \\\\server\\share\\QuantiSheet\\prices.db. Users can't "
    "move or disconnect it while this is set. Every user needs read and "
    "write access to the folder.",
    "CloudHost": "The QuantiSheet Cloud host a company id on its own expands "
    "to in Project Center > Share (default cloud.quantisheet.com). A company "
    "on QuantiSheet Cloud can instead set RelayURL to its full company "
    "address (wss://cloud.quantisheet.com/c/<id>/) and RelayToken to its "
    "company key.",
    "RelayURL": "Address of the company's QuantiSheet collaboration relay, "
    "for example ws://quantisheet-relay:8765. Install the relay with "
    "QuantiSheet Server Setup (task: collaboration relay).",
    "RelayToken": "The relay's access token. On the relay server it is in "
    "C:\\ProgramData\\QuantiSheet\\relay\\relay-token.txt (made when Server Setup "
    "installs the relay). Users can read this value, which they need to "
    "connect.",
    "AIHost": "Address of the local AI runtime server the local AI features use. "
    "Default: http://localhost:11434 (each PC runs its own). Use a shared "
    "server, for example http://ai-server:11434, to avoid installing the "
    "model on every PC.",
    "LogDirectory": "Write log files here instead of each user's profile. "
    "Environment variables are allowed. Each user gets a sub-folder named "
    "after their Windows user name, so Remote Desktop users don't share a "
    "file.",
    "OfflineMode": "Enable to stop QuantiSheet from using the internet at "
    "all: aerial photos, address lookup, site layers, weather, labor-rate "
    "downloads, the signature service and Dropbox are turned off. Drawings, takeoff and "
    "estimating work as normal.",
    "DisableAerial": "Turns off aerial photos, address lookup and site "
    "layers (flood, wetlands, contours). These contact USGS, the US Census "
    "geocoder, FEMA and USFWS.",
    "DisableWeather": "Turns off weather for daily logs (Open-Meteo).",
    "DisableRateLookup": "Turns off labor-rate downloads from the US Bureau "
    "of Labor Statistics.",
    "DisableSignatureService": "Turns off signature-service requests. QuantiSheet's "
    "own signing still works.",
    "DisablePackageStatus": "Turns off Package Tracker > Check Status, "
    "which sends only a tracking number to the carrier it belongs to (UPS, "
    "FedEx, USPS or DHL) when the user clicks it and has that carrier's "
    "keys. Track (opening the carrier's page) still works. OfflineMode "
    "turns this off too.",
    "DontAddPrinter": "Stops QuantiSheet adding the \"QuantiSheet\" printer "
    "by itself. Without this, a few seconds after QuantiSheet first starts "
    "on a PC that does not have the printer, Windows asks once for an "
    "administrator's permission to add it (Windows' own PowerShell does the "
    "adding; QuantiSheet.exe is not run as administrator). Help > Add the "
    "QuantiSheet Printer and the setup's printer task still add it.",
    "DisableBrowserAddon": "Stops QuantiSheet taking PDFs from the Open in "
    "QuantiSheet browser add-on: the add-on's direct line (the browser "
    "starts QuantiSheet to hand it the PDF the user is looking at) and the "
    "quantisheet:// links it opens. Nothing leaves the computer either way; "
    "this is for sites that do not allow browser add-ons to pass files to "
    "programs. Opening PDFs from File > Open, File Explorer and by dragging "
    "is not affected.",
    "DisableErrorReports": "Removes Help > Send Error Reports "
    "Automatically and its tick on the first-start notice. When a user "
    "leaves it on, after an error QuantiSheet sends a short report (what "
    "happened, the QuantiSheet and system versions, where in the program "
    "the error was) to QuantiSheet's Sentry project "
    "(o4512614465404928.ingest.us.sentry.io), and the team copy also to "
    "reports.quantisheet.com. Nothing is sent before the user chooses; no "
    "drawings, job files, file names, prices, names or logs are sent. "
    "OfflineMode turns this off too.",
    "DisableUsageStats": "Removes Help > Share Anonymous Usage Statistics "
    "and its tick on the first-start notice. When a user leaves it on, "
    "QuantiSheet sends the names of the menu commands used, the QuantiSheet "
    "and system versions and a random number made for that copy to "
    "QuantiSheet's PostHog project (us.i.posthog.com). Nothing is sent "
    "before the user chooses; no drawings, file names, typed words, prices "
    "or names are sent. OfflineMode turns this off too.",
    "DisableCloudDrives": "Turns off File > Copies & Cloud > Open from "
    "OneDrive or SharePoint, Open from Google Drive and the matching Save "
    "commands. These contact login.microsoftonline.com, "
    "graph.microsoft.com, the company's SharePoint and OneDrive hosts, "
    "accounts.google.com, oauth2.googleapis.com and www.googleapis.com, "
    "and only after the company's own app ID is set and a user signs in "
    "and runs one of the commands. Files in a synced OneDrive or Google "
    "Drive folder on the PC still open as ordinary files. OfflineMode "
    "turns this off too.",
    "OneDriveClientId": "The Application (client) ID of the company's own "
    "Microsoft Entra app registration (platform Mobile and desktop "
    "applications, redirect URI http://localhost, delegated permissions "
    "Files.ReadWrite.All, Sites.Read.All, User.Read and offline_access), "
    "so users only sign in. Not a secret; no client secret is used.",
    "GoogleDriveClientId": "The Client ID of the company's own Google "
    "Cloud OAuth client of type Desktop app with the Google Drive API "
    "turned on, so users only sign in. The client secret Google issues "
    "with it is typed once in Cloud Drive Settings on each PC.",
    "DisableAccountingLinks": "Turns off Project Center > Accounting Link "
    "(Books Online, Xero and Acumatica) and Estimating Tools > Live Supplier "
    "Prices (ABC Supply), which read a job's costs, item costs and the "
    "company's own supplier prices after a user types the company's own "
    "keys or sign-in for that service. Nothing is written to those "
    "services. Reading the job cost program on the PC uses no internet and stays. "
    "OfflineMode turns this off too.",
    "DisableQuantiLink": "Turns off Home > Send with QuantiLink, which "
    "uploads Project Center files (RFIs, submittals, daily logs, meeting "
    "minutes) to the office's own QuantiLink server and makes share links, "
    "only when a user clicks Send. OfflineMode turns this off too.",
    "QuantiLinkURL": "The address of the office's QuantiLink server, for "
    "example https://files.example.com (https is required). Set it together "
    "with QuantiLinkKey and users can't change the connection.",
    "QuantiLinkKey": "The shared access key (qlt_...) made in QuantiLink "
    "under Account settings > Desktop sync. It is sent only to the "
    "QuantiLink server, never in a web address, and is left out of support "
    "bundles.",
    "DisableAI": "Turns off the local AI features (AI Takeoff, AI review, "
    "brief reading, RFI finder).",
}


def build():
    """The two files' text, (admx, adml), from app/policy.py - the one
    source (tests/test_it_policy checks the shipped files equal it)."""
    names = sum((g[2] for g in GROUPS), [])
    assert sorted(names) == sorted(S), set(S) ^ set(names)
    assert set(EXPLAIN) == set(S), set(S) ^ set(EXPLAIN)
    key = "Software\\Policies\\QuantiSheet"
    admx = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<!-- QuantiSheet Group Policy template. Copy QuantiSheet.admx to',
        '     C:\\Windows\\PolicyDefinitions (or the Central Store) and',
        '     en-US\\QuantiSheet.adml to its en-US sub-folder. -->',
        '<policyDefinitions xmlns:xsd="http://www.w3.org/2001/XMLSchema" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'revision="1.0" schemaVersion="1.0" xmlns="http://schemas.microsoft'
        '.com/GroupPolicy/2006/07/PolicyDefinitions">',
        '  <policyNamespaces>',
        '    <target prefix="quantisheet" '
        'namespace="QuantiSheet.Policies.QuantiSheet" />',
        '    <using prefix="windows" namespace="Microsoft.Policies.Windows" '
        '/>',
        '  </policyNamespaces>',
        '  <resources minRequiredRevision="1.0" />',
        '  <supportedOn>', '    <definitions>',
        '      <definition name="SUPPORTED_QuantiSheet" '
        'displayName="$(string.SUPPORTED_QuantiSheet)" />',
        '    </definitions>', '  </supportedOn>', '  <categories>',
        '    <category name="QuantiSheet" displayName="$(string.QuantiSheet)" />']
    for gid, _n, _ in GROUPS:
        admx.append(f'    <category name="{gid}" displayName="$(string.'
                    f'Cat_{gid})"><parentCategory ref="QuantiSheet" />'
                    '</category>')
    admx += ['  </categories>', '  <policies>']
    for gid, _n, group in GROUPS:
        for k in group:
            head = (f'    <policy name="{k}" class="Both" displayName="$('
                    f'string.{k})" explainText="$(string.{k}_Help)" ')
            if S[k][0] is bool:
                admx += [head + f'key="{key}" valueName="{k}">',
                         f'      <parentCategory ref="{gid}" />',
                         '      <supportedOn ref="SUPPORTED_QuantiSheet" />',
                         '      <enabledValue><decimal value="1" />'
                         '</enabledValue>',
                         '      <disabledValue><decimal value="0" />'
                         '</disabledValue>', '    </policy>']
            else:
                admx += [head + f'presentation="$(presentation.{k})" '
                         f'key="{key}">',
                         f'      <parentCategory ref="{gid}" />',
                         '      <supportedOn ref="SUPPORTED_QuantiSheet" />',
                         '      <elements>',
                         f'        <text id="{k}" valueName="{k}" '
                         'required="true" />',
                         '      </elements>', '    </policy>']
    admx += ['  </policies>', '</policyDefinitions>', '']
    adml = [
        '<?xml version="1.0" encoding="utf-8"?>',
        '<policyDefinitionResources xmlns:xsd="http://www.w3.org/2001/'
        'XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" '
        'revision="1.0" schemaVersion="1.0" xmlns="http://schemas.microsoft'
        '.com/GroupPolicy/2006/07/PolicyDefinitions">',
        '  <displayName>QuantiSheet</displayName>',
        '  <description>QuantiSheet settings managed by the IT department.'
        '</description>',
        '  <resources>', '    <stringTable>',
        '      <string id="QuantiSheet">QuantiSheet</string>',
        '      <string id="SUPPORTED_QuantiSheet">QuantiSheet 1.0.0 and '
        'later</string>']
    for gid, name, _ in GROUPS:
        adml.append(f'      <string id="Cat_{gid}">{e(name)}</string>')
    for k in S:
        adml.append(f'      <string id="{k}">{e(S[k][1])}</string>')
        adml.append(f'      <string id="{k}_Help">{e(EXPLAIN[k])}</string>')
    adml += ['    </stringTable>', '    <presentationTable>']
    for k in S:
        if S[k][0] is not bool:
            adml += [f'      <presentation id="{k}">',
                     f'        <textBox refId="{k}"><label>{e(k)}:</label>'
                     '</textBox>', '      </presentation>']
    adml += ['    </presentationTable>', '  </resources>',
             '</policyDefinitionResources>', '']
    return "\n".join(admx), "\n".join(adml)


def paths():
    d = os.path.join(ROOT, "installer", "policy")
    return (os.path.join(d, "QuantiSheet.admx"),
            os.path.join(d, "en-US", "QuantiSheet.adml"))


def main():
    for path, text in zip(paths(), build()):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    print("written", len(S), "settings")


if __name__ == "__main__":
    main()
