"""Copy the website's Terms of Use into the app, word for word (Dec 28,
2026: one set of Terms for quantisheet.com and every version of
QuantiSheet). Writes app/legal_terms.py from https://quantisheet.com/terms.html
(or a saved copy of that page):

    python tools/sync_terms.py [terms.html]

Only the page's <article class="legal"> is taken. Its links are made full
addresses, its headings are moved down one level for the Help window, and
the website's "Back to the home page" link is left out. The text itself
is not changed."""
import hashlib
import os
import re
import sys
import urllib.request

URL = "https://quantisheet.com/terms.html"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "app", "legal_terms.py")


def article(page):
    a = page.index('<article class="legal">') + len('<article class="legal">')
    body = page[a:page.index("</article>", a)]
    body = re.sub(r'\s*<p><a href="index.html">[^<]*</a></p>\s*', "\n", body)
    body = re.sub(r'href="/([^"]*)"', r'href="https://quantisheet.com/\1"', body)
    body = re.sub(r'href="(?!https?:|mailto:)([^"]+)"', r'href="https://quantisheet.com/\1"', body)
    body = re.sub(r"<(/?)h2>", r"<\1h3>", body)
    body = re.sub(r"<(/?)h1>", r"<\1h2>", body)
    return body.strip() + "\n"


def main():
    if len(sys.argv) > 1:
        page = open(sys.argv[1], encoding="utf-8").read()
    else:
        page = urllib.request.urlopen(URL, timeout=30).read().decode("utf-8")
    body = article(page)
    date = re.search(r"Last updated: ([A-Z][a-z]+ \d{1,2}, \d{4})", body).group(1)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write('"""The Terms of Use, word for word as ' + URL + '\n'
                "shows them (written by tools/sync_terms.py; don't edit by hand)."
                '"""\n\n')
        f.write(f"URL = {URL!r}\n")
        f.write(f"UPDATED = {date!r}\n")
        f.write(f"SHA256 = {hashlib.sha256(body.encode()).hexdigest()!r}\n")
        f.write(f"HTML = {body!r}\n")
    print("wrote", OUT, date)


if __name__ == "__main__":
    main()
