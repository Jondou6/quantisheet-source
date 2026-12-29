"""Terms 1.1 and the Privacy page match what the program does now (Jon,
Nov 25: "update all the terms and conditions ... deep dive")."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import legal, policy                               # noqa: E402


def test_terms_version_and_new_sections():
    """Dec 28: the app shows the website's Terms of Use word for word
    (app/legal_terms.py, from https://quantisheet.com/terms.html)."""
    t = legal.terms_html()
    assert legal.TERMS_VERSION == "1.3" and "December 28, 2026" in t
    assert "https://quantisheet.com/terms.html" in t
    for word in ("QuantiSheet Terms of Use", "GNU Affero General Public License",
                 "Microsoft Store", "No warranty", "Limit of liability",
                 "Governing law", "Contact"):
        assert word in t, word
    # the old wording that fought the open-source license is gone
    assert "sublicense or redistribute" not in t
    assert "reverse-engineer" not in t


def test_privacy_names_everything_that_can_leave_the_computer():
    p = legal.privacy_html()
    for word in ("Send with QuantiLink", "who sent them", "Signature "
                 "timestamps", "Time Log", "Your name on your work",
                 "License key and sign-in", "Back Office and ClaimIT",
                 "Back Office self-service", "web browser", "package "
                 "status", "automatic error reports"):
        assert word in p, word
    # every internet feature IT can turn off is on the page by name
    for cat, (setting, _hosts) in policy.NETWORK.items():
        if setting in ("DisableUpdateCheck", "DisableErrorReports"):
            continue                      # shown in the team copy's part
        key = {"aerial": "Site and address lookups", "weather": "Weather",
               "rates": "BLS", "esignsvc": "the signature service", "dropbox": "Dropbox",
               "gcportal": "GC Portal Link", "mcloud": "Model Cloud Link",
               "teamchat": "Team Chat",
               "quantilink": "QuantiLink", "ai": "AI features",
               "packages": "Package status",
               "review": "Reviews with people outside the office",
               "accounting": "Accounting and supplier links",
               "clouddrives": "OneDrive, SharePoint and Google Drive",
               "cloudai": "Cloud AI with your own key",
               "usagestats": "Share Anonymous Usage Statistics"}[cat]
        assert key in p, cat


def test_team_copy_privacy_covers_error_reports(monkeypatch):
    from app import updatecheck
    monkeypatch.setattr(updatecheck, "team_build", lambda: True)
    p = legal.privacy_html()
    assert "Error reports (team copy)" in p
    assert "Send Error Reports Automatically" in p


def test_third_party_list_has_what_ships():
    names = " ".join(n for n, _l, _u in legal.THIRD_PARTY)
    for word in ("PyMuPDF", "PySide6", "OpenCV", "NumPy", "pyHanko",
                 "openpyxl", "python-pptx", "Shapely", "lxml", "ezdxf",
                 "Modulor", "manifold3d", "websockets", "certifi"):
        assert word in names, word
    assert "offered under the GNU AGPL v3" in legal.third_party_html()


def test_publisher_and_contact_are_filled_in():
    """Jon, Dec 9: the developer and publisher is the company, Allstate
    Services LLC - the Terms are with it, it holds the copyright, and Help
    > About names it. Support is support@quantisheet.com; the program's own
    name stays "QuantiSheet". Dec 28: the website's Terms name South
    Carolina, Horry County."""
    t = legal.terms_html()
    assert 'Allstate Services LLC ("we")' in t
    assert "Dougherty" not in t and "All State" not in t
    assert "mailto:support@quantisheet.com" in t
    assert "State of South Carolina" in t and "Horry County" in t
    assert "support@quantisheet.com" in legal.privacy_html()
    a = legal.about_html()
    assert "mailto:support@quantisheet.com" in a
    assert "© 2026 Allstate Services LLC." in a
    assert ">Developer</td>\n<td>Allstate Services LLC</td>" in a
    assert "Dougherty" not in a
    assert legal.developer() == "Allstate Services LLC"
    assert legal._pub()["name"] == "QuantiSheet"


def test_liability_cap_has_a_floor():
    """Jon, Nov 25: a cap with a US $100 floor so a free copy's cap isn't
    zero, and no limit where the law forbids one (Dec 28: the website's
    words)."""
    t = " ".join(legal.terms_html().split())
    assert ("WILL NOT EXCEED THE GREATER OF THE AMOUNT YOU PAID US FOR "
            "QUANTISHEET IN THE 12 MONTHS BEFORE THE CLAIM AROSE (EXCLUDING "
            "OPTIONAL DONATIONS) OR ONE HUNDRED U.S. DOLLARS ($100)") in t
    assert "Some places do not allow these limits" in t


def test_app_terms_are_the_websites_word_for_word():
    """Dec 28: one set of Terms. The app's copy is the website's article
    with only its links made full addresses, its headings one level down
    and the "Back to the home page" link left out (tools/sync_terms.py);
    nobody edits it by hand."""
    import hashlib
    import os
    import re
    from app import legal_terms
    assert hashlib.sha256(legal_terms.HTML.encode()).hexdigest() == legal_terms.SHA256
    assert legal_terms.UPDATED == "December 28, 2026"
    assert legal_terms.HTML in legal.terms_html()
    # no relative links left (they'd point nowhere inside the app)
    for href in re.findall(r'href="([^"]+)"', legal_terms.HTML):
        assert href.startswith(("https://", "mailto:")), href
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.exists(os.path.join(root, "tools", "sync_terms.py"))


def test_every_version_names_the_same_developer():
    """Jon, Dec 9: the company is the developer on every version. The web
    build (which the iPhone, iPad and Android apps carry) and the Windows
    installers say the name Help > About says."""
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    name = legal.PUBLISHER["legal_name"]
    assert name == "Allstate Services LLC"

    def read(*parts):
        with open(os.path.join(root, *parts), encoding="utf-8") as fh:
            return fh.read()
    web = read("web_app", "web-qs.js")
    assert re.search(r'const DEVELOPER = "([^"]+)"', web).group(1) == name
    assert "qsWelcomeDeveloper" in web
    for iss in ("quantisheet.iss", "quantisheet_server.iss"):
        assert f'#define AppPublisher "{name}"' in read("installer", iss)
    assert f"AppPublisher={name}" in read("installer",
                                          "quantisheet_claims.iss")
    stamp = read("installer", "version_info.txt")
    assert f"StringStruct('CompanyName', '{name}')" in stamp
    assert f"'Copyright (C) 2026 {name}.'" in stamp


def test_terms_have_legals_four_added_lines():
    """Dec 29: Construction Legal's lines for features that still ship
    (signatures, Back Office and ClaimIT, cost data, QuantiLink), added to
    the website's Terms and copied here word for word. Still version 1.3:
    neither copy had shipped yet."""
    t = " ".join(legal.terms_html().split())
    for words in ("Built-in signature tools place visual or electronic marks",
                  "Back Office, invoicing, and ClaimIT features are administrative aids only",
                  "rough planning averages, not current supplier quotes",
                  "If you use QuantiLink or sharing features"):
        assert words in t, words
    assert legal.TERMS_VERSION == "1.3"
