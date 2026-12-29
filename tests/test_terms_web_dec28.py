"""Dec 28: one set of Terms. The web build (iPhone, iPad, Android) links
the website's Terms of Use from the >> menu and the phone's More sheet; the
desktop shows the same text in Help > Terms of Service (app/legal_terms.py)."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(*p):
    return open(os.path.join(ROOT, *p), encoding="utf-8").read()


def test_web_menu_and_more_sheet_link_the_terms():
    qs = _read("web_app", "web-qs.js")
    assert 'const TERMS_URL = "https://quantisheet.com/terms.html"' in qs
    assert 'termsLink("qsTermsMenu"' in qs and "qsTermsMenu:" in qs
    assert "termsUrl: TERMS_URL" in qs
    phone = _read("web_app", "web-phone.js")
    assert '"qsMoreTerms", "Terms of Use"' in phone
    assert "window.QSWeb.termsUrl" in phone


def test_desktop_terms_point_at_the_same_page():
    from app import legal, legal_terms
    assert legal_terms.URL == "https://quantisheet.com/terms.html"
    assert legal_terms.URL in legal.terms_html()


def test_terms_of_use_is_translated():
    import json
    for lang in ("es", "fr"):
        assert "Terms of Use" in json.loads(_read("app", "data", "lang", f"{lang}.json"))["strings"]
