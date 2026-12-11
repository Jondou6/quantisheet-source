"""Build the QuantiSheet Features and How-To Guide PDFs: one for Windows,
one for Mac and one for iPad and iPhone.
Chromium (Playwright) renders each; pypdf adds the cover and bookmarks.

    python docs/guide/build.py all OUT_DIR        the four guides
    python docs/guide/build.py windows OUT.pdf    one guide (windows, mac, linux, ios)
    python docs/guide/build.py 1.1.61 OUT.pdf     the old form: Windows, that version
    python docs/guide/build.py check              read every source, build nothing

tools/build_guides.py does the whole job for a release (menus, the three
PDFs, the copy the program ships). See README.md in this folder.

platforms.json says, for each guide, which source it is written from, the
version it covers and its "flags". A source line can be for some guides
only:

    [win] a line            only where the flag is set (win, mac, linux, desktop, ios)
    [!mac] a line           only where it is not (also [!1.1.61]: before it)
    [1.1.61] a line         only when the guide's version is 1.1.61 or later
    [win 1.1.61] a line     both
    {{store<w6s|words}}     iPad and iPhone: only while the App Store build
                            ("store_build") is older than web stage w6s
    @if mac ... @endif      the same, for a block of lines
    some {{win|words}} here the same, inside a line

So the Mac guide never lists a feature its version doesn't have yet: when
the Mac build moves up, change its version in platforms.json and the
lines appear. A "(1.1.61)" tag left in a guide for an older version stops
the build.

Chapter 8 (every menu command) comes from menus/<version>.json, the
newest one not after the guide's version: pytest tests/dump_menus_once.py
writes it (tools/build_guides.py runs that).

    @img name.jpg | caption | width%     a picture from img/
"""
import base64
import datetime
import html
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
LOGO = os.path.join(HERE, "logo512.png")
V = ""              # the version the guide being built covers
P = {}              # its entry in platforms.json
WORK = HERE         # where the pages are written while building
# the developer and publisher (Jon, Dec 9), as Help > About names it
PUBLISHER = "Allstate Services LLC"


def _logo_uri():
    with open(LOGO, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def app_version():
    ns = {}
    with open(os.path.join(ROOT, "app", "__init__.py"), encoding="utf-8") as f:
        exec(f.read(), ns)                                # noqa: S102
    return ns["__version__"]


def web_stage():
    """WEB_STAGE in tools/build_web_app.py (the web build iPad and iPhone
    run), read without importing it."""
    with open(os.path.join(ROOT, "tools", "build_web_app.py"),
              encoding="utf-8") as f:
        m = re.search(r'^WEB_STAGE = "([^"]+)"', f.read(), re.M)
    return m.group(1) if m else ""


def platforms():
    with open(os.path.join(HERE, "platforms.json"), encoding="utf-8") as f:
        return json.load(f)


def platform_version(p):
    """"app": the program's version; "web": that and the web stage; or
    the version written in platforms.json (a build that lags)."""
    v = p["version"]
    if v == "app":
        return app_version()
    if v == "web":
        return f"{app_version()}-{web_stage()}"
    return v


def vkey(v):
    """1.1.61 -> (1, 1, 61); 1.1.60-w6t -> (1, 1, 60) (the letters after
    the dash are the web stage, compared apart)."""
    return tuple(int(x) for x in re.findall(r"\d+", v.split("-")[0]))


# ------------------------------------------------ lines for some guides only
def _stage(v):
    """1.1.60-w6p -> (3, "w6p"): web stages in the order they were made."""
    st = v.split("-")[1] if "-" in v else v
    return (len(st), st)


def _holds(cond, flags, version):
    for tok in cond.split():
        no = tok.startswith("!")
        tok = tok.lstrip("!")
        if re.fullmatch(r"\d+(\.\d+)+", tok):
            yes = vkey(version) >= vkey(tok)
        elif tok.startswith("store<"):
            # the App Store build (platforms.json "store_build") is older
            # than this web stage: the tool is not in the store app yet
            yes = _stage(P.get("store_build", version)) < _stage(tok[6:])
        else:
            yes = tok in flags
        if yes == no:
            return False
    return True


_COND = r"!?store<[a-z0-9]+|!?[a-z]+|!?\d+(?:\.\d+)+"
_PREFIX = re.compile(rf"\[((?:{_COND})(?: (?:{_COND}))*)\] ")
_INLINE = re.compile(rf"\{{\{{((?:{_COND})(?: (?:{_COND}))*)\|(.*?)\}}\}}")

# on a Mac the same keys and words have other names
MAC_WORDS = [
    (r"\bCtrl\b", "Command"), (r"\bAlt\b", "Option"),
    (r"\bCommand Prompt\b", "Terminal window"),
    (r"\b(a|A) PC\b", r"\1 Mac"), (r"\bPCs\b", "Macs"), (r"\bPC\b", "Mac"),
]


# on Linux the keys are the same; a PC is "a computer"
LINUX_WORDS = [
    (r"\bCommand Prompt\b", "terminal"),
    (r"\b(a|A) PC\b", r"\1 computer"), (r"\bPCs\b", "computers"),
    (r"\bPC\b", "computer"),
]


# the Android guide is the iPad and iPhone guide's text (the same web
# build in another app): a phone and a tablet, not an iPhone and an iPad
ANDROID_WORDS = [
    (r"\b(a|A)n iPad (and|or) an iPhone\b", r"\1n Android phone \2 tablet"),
    (r"\b(a|A)n iPad (and|or) iPhone\b", r"\1n Android phone \2 tablet"),
    (r"\biPad and iPhone\b", "Android"),
    (r"\b(a|A)n iPhone\b", r"\1 phone"), (r"\b(a|A)n iPad\b", r"\1 tablet"),
    (r"\biPhone\b", "phone"), (r"\biPad\b", "tablet"),
]


def _mac_words(text, words=MAC_WORDS):
    for a, b in words:
        text = re.sub(a, b, text)
    return text


def for_platform(src, flags, version):
    """The source with only this guide's lines, blocks and words. In the
    Mac guide the keys and words get their Mac names, except in lines and
    words written for the Mac itself ([mac], {{mac|...}}, @if mac). The
    Linux and Android guides change their words the same way."""
    # the guide whose words change (Mac or Linux), and its word list
    mine = next((f for f in ("mac", "linux", "android") if f in flags), "")
    mac, words = bool(mine), {"linux": LINUX_WORDS,
                              "android": ANDROID_WORDS}.get(mine, MAC_WORDS)
    out, stack = [], []

    def own(cond):                # written for this platform: left as typed
        return mine in cond.split()

    for raw in src.splitlines():
        line = raw.rstrip()
        m = re.fullmatch(r"@if (.+)", line)
        if m:
            stack.append((_holds(m.group(1), flags, version), own(m.group(1))))
            continue
        if line == "@endif":
            if not stack:
                raise SystemExit("@endif without @if")
            stack.pop()
            continue
        if not all(ok for ok, _ in stack):
            continue
        typed = any(o for _, o in stack)
        m = _PREFIX.match(line)
        if m:
            if not _holds(m.group(1), flags, version):
                continue
            typed = typed or own(m.group(1))
            line = line[m.end():]
        kept = []

        def piece(k):
            if not _holds(k.group(1), flags, version):
                return ""
            if mac and own(k.group(1)):
                kept.append(k.group(2))
                return f"\x00{len(kept) - 1}\x00"
            return k.group(2)
        line = _INLINE.sub(piece, line)
        if mac and not typed:
            line = _mac_words(line, words)
        line = re.sub(r"\x00(\d+)\x00", lambda k: kept[int(k.group(1))], line)
        out.append(line)
    if stack:
        raise SystemExit("@if without @endif")
    return "\n".join(out)


def newer_tags(text, version):
    """Version tags such as (1.1.61) that are later than this guide's
    version: a feature the platform doesn't have yet."""
    bad = []
    for n, line in enumerate(text.splitlines(), 1):
        for m in re.finditer(r"\b(\d+\.\d+\.\d+)\b", line):
            if line.startswith("@") and not line.startswith("@h"):
                continue
            if vkey(m.group(1)) > vkey(version) and vkey(m.group(1))[0] == 1:
                bad.append((n, m.group(1), line[:90]))
    return bad


CSS = """
@page { size: Letter; margin: 0.95in 0.88in 0.9in 0.88in; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: 'Liberation Sans', Arial, Helvetica, sans-serif;
       font-size: 10.6pt; line-height: 1.55; color: #2b1f1e; }
b { color: #9a1f1f; }
a { color: #b8312b; }
h1 { font-size: 20pt; color: #8e1b1b; margin: 0 0 14px; padding-bottom: 10px;
     border-bottom: 2.4px solid #d23a33; line-height: 1.2; }
h1.page { break-before: page; }
h1.same { margin-top: 26px; }
h2 { font-size: 13.2pt; color: #b8312b; margin: 20px 0 8px; line-height: 1.25;
     break-after: avoid; }
h3 { font-size: 10.6pt; color: #9a1f1f; margin: 12px 0 6px; break-after: avoid; }
p { margin: 0 0 8px; }
ul, ol { margin: 0 0 9px; padding-left: 22px; }
li { margin: 0 0 3px; padding-left: 2px; }
li.sub { margin-left: 22px; list-style: circle; }
code { font-family: 'Liberation Mono', Consolas, monospace; font-size: 9.4pt;
       background: #f6eeed; padding: 1px 4px; border-radius: 3px; }
table.keys { width: 100%; border-collapse: collapse; font-size: 9.8pt;
             margin: 4px 0 12px; }
table.keys th { background: #8e1b1b; color: #fff; text-align: left;
                padding: 7px 9px; font-weight: bold; }
table.keys td { padding: 6px 9px; border-bottom: 1px solid #ead9d7;
                vertical-align: middle; }
table.keys tr:nth-child(even) td { background: #fbf3f2; }
table.keys td:first-child, table.keys th:first-child { width: 55%; }
table.keys tr { break-inside: avoid; }
thead { display: table-header-group; }
.toc h1 { margin-bottom: 8px; }
.toc .row { display: flex; justify-content: space-between; align-items: baseline;
            border-bottom: 1px dotted #d6c2c0; padding: 7px 0 5px; }
.toc a.row { color: inherit; text-decoration: none; }
.toc .row.top { font-size: 11.4pt; padding: 9px 0 6px; }
.toc .row.sub { font-size: 9.8pt; padding-left: 22px; }
.toc .row .n { color: #b8312b; font-weight: bold; }
.dummy { break-after: page; }
figure { margin: 10px 0 14px; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; max-height: 4.4in; border: 1px solid #e3d3d1;
             border-radius: 4px; }
figure.row { display: flex; gap: 10px; justify-content: center;
             align-items: flex-start; }
figure.row div { flex: 1; }
figcaption { font-size: 8.8pt; color: #6d5e5c; margin-top: 4px; }
.note { background: #fbf3f2; border-left: 3.2px solid #d23a33; padding: 8px 12px;
        margin: 6px 0 12px; break-inside: avoid; }
.wm { position: fixed; left: 50%; top: 50%; width: 4.6in; height: 4.6in;
      margin: -2.3in 0 0 -2.3in; opacity: 0.06; z-index: -1; }
"""

COVER = """<!doctype html><html><head><meta charset="utf-8"><style>
@page { size: Letter; margin: 0; }
html, body { margin: 0; }
body { width: 8.5in; height: 11in; font-family: 'Liberation Sans', Arial, sans-serif;
  color: #fff; background: linear-gradient(170deg, #ec4b42 0%, #d23a33 50%, #a91d1d 100%);
  position: relative; overflow: hidden; }
.k { position: absolute; left: 0.9in; top: 2.65in; letter-spacing: 4px; font-size: 13pt;
     color: #ffe3e0; }
.t { position: absolute; left: 0.9in; top: 3.15in; font-size: 44pt; font-weight: bold;
     line-height: 1.12; }
.s { position: absolute; left: 0.9in; top: 4.72in; font-size: 18pt; color: #fff3f2; }
.logo { position: absolute; left: 0.9in; top: 0.9in; width: 1.25in; height: 1.25in;
        border-radius: 0.22in; box-shadow: 0 6px 18px rgba(80,0,0,.35); }
.v { position: absolute; left: 0.9in; top: 9.45in; background: #fff; color: #a91d1d;
     font-weight: bold; font-size: 15pt; padding: 9px 16px; border-radius: 22px; }
.c { position: absolute; left: 0.9in; top: 10.1in; font-size: 9.5pt; color: #ffe3e0;
     line-height: 1.5; }
</style></head><body>
<img class="logo" src="{LOGO}">
<div class="k">QUANTISHEET</div>
<div class="t">Features and<br>How-To Guide</div>
<div class="s">{SUB}</div>
<div class="v">Version {V}</div>
<div class="c">{COVERS}<br>&copy; {YEAR} {PUBLISHER}</div>
</body></html>"""

def footer():
    return ("<div style=\"width:100%;font-family:'Liberation Sans',Arial,sans-serif;"
            "font-size:11px;color:#8a7d7c;padding:0 0.8in;\">"
            "<div style=\"border-top:1px solid #e9dedd;padding-top:8px;display:flex;"
            "justify-content:space-between;\"><span>QuantiSheet&nbsp; | &nbsp;"
            + html.escape(P.get("footer", "Features and How-To Guide"))
            + "&nbsp; | &nbsp;Version " + V +
            "</span><span>Page <span class=\"pageNumber\"></span></span></div></div>")


def image_uri(name):
    path = os.path.join(HERE, "img", name)
    if not os.path.isfile(path):
        raise SystemExit("picture not found: docs/guide/img/" + name)
    kind = "png" if name.lower().endswith(".png") else "jpeg"
    with open(path, "rb") as f:
        return f"data:image/{kind};base64," + base64.b64encode(f.read()).decode()


def figure(spec):
    """@img a.jpg | caption | 60%   or, side by side,
    @img a.jpg + b.jpg | caption | 30%"""
    parts = [x.strip() for x in spec.split("|")]
    names = [x.strip() for x in parts[0].split("+")]
    cap = parts[1] if len(parts) > 1 else ""
    width = parts[2] if len(parts) > 2 else ""
    style = f' style="width:{width}"' if width else ""
    imgs = "".join(f'<img src="{image_uri(n)}"{style} alt="{html.escape(cap)}">'
                   for n in names)
    return ('<figure>' + imgs + (f"<figcaption>{inline(cap)}</figcaption>"
                                 if cap else "") + "</figure>")


def inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"\[\[(.+?)\]\]", lambda m: f'<a href="{m.group(1)}">{m.group(1)}</a>', s)
    s = re.sub(r"`(.+?)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return s.replace("{V}", V).replace("{STORE}", P.get("store_build", ""))\
        .replace("{PUBLISHER}", PUBLISHER)


def parse(src):
    """-> (body html, toc entries [(level, title, id)])"""
    out, toc, lst = [], [], None
    table = None

    def close():
        nonlocal lst
        if lst:
            out.append(f"</{lst}>")
            lst = None

    n = 0
    for raw in src.splitlines():
        line = raw.rstrip()
        if table is not None:
            if line == "@endtable":
                rows = table
                out.append('<table class="keys"><thead><tr>' + "".join(
                    f"<th>{inline(c)}</th>" for c in rows[0]) + "</tr></thead><tbody>")
                for r in rows[1:]:
                    out.append("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r)
                               + "</tr>")
                out.append("</tbody></table>")
                table = None
            else:
                table.append([c.strip() for c in line.split("|")])
            continue
        if not line:
            close()
            continue
        if line == "@table":
            close()
            table = []
            continue
        if line.startswith("@img "):
            close()
            out.append(figure(line[5:]))
            continue
        if line.startswith("@note "):
            close()
            out.append(f'<div class="note">{inline(line[6:])}</div>')
            continue
        m = re.match(r"@h([123]) (.+)$", line)
        if m:
            close()
            lvl = int(m.group(1))
            parts = [p.strip() for p in m.group(2).split("|")]
            title, hid = parts[0], (parts[1] if len(parts) > 1 else f"x{n}")
            n += 1
            cls = ""
            if lvl == 1:
                cls = ' class="same"' if "samepage" in parts else ' class="page"'
            out.append(f'<h{lvl} id="{hid}"{cls}>{inline(title)}</h{lvl}>')
            if lvl == 1 or (lvl == 2 and re.match(r"\d+\.\d+ ", title)):
                toc.append((lvl, title, hid))
            continue
        if line.startswith("  - "):
            out.append(f'<li class="sub">{inline(line[4:])}</li>')
            continue
        if line.startswith("- "):
            if lst != "ul":
                close()
                out.append("<ul>")
                lst = "ul"
            out.append(f"<li>{inline(line[2:])}</li>")
            continue
        if re.match(r"1\. ", line):
            if lst != "ol":
                close()
                out.append("<ol>")
                lst = "ol"
            out.append(f"<li>{inline(line[3:])}</li>")
            continue
        close()
        out.append(f"<p>{inline(line)}</p>")
    close()
    return "\n".join(out), toc


def page_html(body, toc, pages):
    rows = []
    for lvl, title, hid in toc:
        num = pages.get(hid, 88)
        cls = "top" if lvl == 1 else "sub"
        # each row is a link to its topic (Jon, Nov 25); link_contents()
        # points it at the page once the cover is added
        rows.append(f'<a class="row {cls}" href="#{hid}"><span>'
                    f'{inline(title)}</span><span class="n">{num}</span></a>')
    return ("<!doctype html><html><head><meta charset='utf-8'><title>QuantiSheet "
            f"{html.escape(P.get('title', 'Features and How-To Guide'))} (Version {V})</title><style>{CSS}</style>"
            "</head><body><img class='wm' src='" + _logo_uri() + "'>"
            "<div class='dummy'>&nbsp;</div>"
            "<div class='toc'><h1>Contents</h1>" + "".join(rows) + "</div>"
            + body + "</body></html>")


def render(html_path, pdf_path, with_footer=True):
    js = os.path.join(HERE, "render.js")
    subprocess.run(["node", js, html_path, pdf_path, json.dumps(
        footer() if with_footer else "")], check=True, cwd=HERE)


def heading_pages(pdf_path, toc):
    """id -> printed page number, from the PDF outline Chromium wrote."""
    import pypdf
    r = pypdf.PdfReader(pdf_path)
    found = {}

    def walk(items):
        for it in items:
            if isinstance(it, list):
                walk(it)
            else:
                found.setdefault(" ".join(it.title.split()),
                                 r.get_destination_page_number(it) + 1)
    walk(r.outline)
    pages = {}
    for lvl, title, hid in toc:
        t = html.unescape(inline(title).replace("<b>", "").replace("</b>", ""))
        t = " ".join(t.split())
        if t in found:
            pages[hid] = found[t]
        else:
            print("NOT IN OUTLINE:", t)
    return pages


def link_contents(w, pages):
    """Point every contents row's link at its topic's page. Chromium
    writes the links to named places (the heading ids), which are lost
    when the cover is put in front; each becomes a jump to the page.
    Returns how many links were set."""
    from pypdf.generic import ArrayObject, NameObject
    n = 0
    for page in w.pages:
        for ref in page.get("/Annots") or []:
            a = ref.get_object()
            if a.get("/Subtype") != "/Link":
                continue
            dest = a.get("/Dest")
            act = a.get("/A")
            if dest is None and act is not None and \
                    act.get_object().get("/S") == "/GoTo":
                dest = act.get_object().get("/D")
            name = str(dest).lstrip("/") if isinstance(dest, str) else None
            if name not in pages:
                continue
            target = w.pages[pages[name] - 1]
            a[NameObject("/Dest")] = ArrayObject(
                [target.indirect_reference, NameObject("/Fit")])
            if "/A" in a:
                del a["/A"]
            n += 1
    return n


# ------------------------------------------------- the command reference
# other companies' product names never appear in the guide (Jon, Nov 23):
# only open source we use (Tesseract, Ollama) and the platform (Windows)
PRODUCT_WORDS = [
    (r"\s*\(for Excel\)", " (for a spreadsheet)"),
    (r"Link Quantities to Excel", "Link Quantities to a Spreadsheet"),
    (r"Excel Workbook", "Workbook"), (r"Word Document", "Document"),
    (r"PowerPoint", "Slides"), (r"\s*\(Excel\)", " (.xlsx)"),
    (r"\bExcel\b", "spreadsheet"), (r"AutoCAD\s+", ""),
    (r"Google Earth \(KML,", "KML ("), (r"Google Earth\s*", ""),
    (r"Sage 300 Job Cost", "Job Cost"),
    (r"^Sage 300$", "Job Cost Export"), (r"\bSage( 300)?\b", "accounting"),
    (r"CivilBid[- ]Coded", "Cost-Coded"), (r"CivilBid codes", "cost codes"),
    (r"^CivilBid Library$", "Coded Library"),
    (r"Export to CivilBid", "Export to Civil Estimating"),
    (r"^CivilBid$", "Civil Export"),
    (r"CivilBid|HeavyBid", "civil estimating"),
    (r"Microsoft Project|MS Project", "XML schedule"),
    (r"Primavera\s*P6|\bP6\b", "XER"), (r"\bOutlook\b", "email"),
    (r"QuickBooks", "accounting"), (r"\bhh2\b", "payroll"),
    (r"FedEx, UPS, USPS,? (?:and|&) DHL", "parcel carriers"),
    (r"YouTube", "video"), (r"Dropbox", "Cloud Storage"), (r"Bluebeam|Acrobat|Adobe", ""),
]


# commands whose own name has a product's name in it are printed as the
# program shows them, so they can be found (the bid form commands, 1.1.61)
KEEP_NAMES = ("Fill Bid Form from Excel",)


def scrub(text):
    text = text.replace("&&", "&")
    if any(k in text for k in KEEP_NAMES):
        return re.sub(r"\s{2,}", " ", text).strip()
    for a, b in PRODUCT_WORDS:
        text = re.sub(a, b, text)
    return re.sub(r"\s{2,}", " ", text).strip()


def menus_file(version):
    """menus/<version>.json: the newest one not after this version."""
    folder = os.path.join(HERE, "menus")
    best = None
    for name in os.listdir(folder) if os.path.isdir(folder) else []:
        if not name.endswith(".json"):
            continue
        v = name[:-5]
        if vkey(v) <= vkey(version) and (best is None or vkey(v) > vkey(best)):
            best = v
    return (os.path.join(folder, best + ".json"), best) if best else (None, None)


def command_reference(path, mac=False, skip=()):
    """@-source lines for the chapter listing every menu and ribbon tab."""
    data = json.load(open(path, encoding="utf-8"))
    out = ["@h1 8. Every command, menu by menu | commands"]
    if mac:
        out.append(
            "Every command in the menus, with its shortcut. Type any of "
            "these names in **Command+K** to find it. This list is read from "
            "the program itself. On a Mac, About, Preferences and Quit are "
            "under the **QuantiSheet** menu at the left of the menu bar, and "
            "a command that needs something only Windows has says so when "
            "you choose it.")
    else:
        out.append(
            "Every command in the menus, as the program shows them, with its "
            "shortcut. Press **F10** (or Alt) to open the menus from the "
            "keyboard, or type any of these names in **Ctrl+K**.")

    def keys(k):
        if not mac:
            return k
        return (k.replace("Ctrl+", "Command+").replace("Alt+", "Option+")
                .replace("Meta+", "Control+"))

    def skipped(name):
        return any(w.lower() in name.lower() for w in skip)

    def rows(items, prefix, acc):
        for it in items:
            name = scrub(it["text"]).replace("…", "").strip()
            if not name or skipped(name):
                continue
            if it.get("menu"):
                rows(it["menu"], prefix + [name], acc)
            else:
                acc.append((" > ".join(prefix[1:]), name, keys(it.get("keys", ""))))

    for top in data["menus"]:
        title = scrub(top["text"]).strip()
        acc = []
        rows(top.get("menu", []), [title], acc)
        if not acc:
            continue
        out.append(f"@h2 {title} menu")
        out.append("@table")
        out.append("Command | Shortcut")
        for sub, name, k in acc:
            label = (sub + " > " + name) if sub else name
            out.append(f"{label} | {k}")
        out.append("@endtable")
    out.append("@h2 Ribbon tabs")
    out.append("The ribbon groups the same commands by task. Each tab and its "
               "groups:")
    for tab, groups in data["ribbon"].items():
        parts = []
        for g, btns in groups.items():
            names = [scrub(b.get("label") or b.get("action") or "")
                     .replace("\n", " ") for b in btns]
            names = [n for n in names if n and not skipped(n)]
            if names:
                parts.append(f"**{scrub(g)}:** " + ", ".join(names))
        if parts:
            out.append(f"@h3 {scrub(tab)} tab")
            for p_ in parts:
                out.append("- " + p_)
    return "\n".join(out)


def source(name, version=None, store_is_this_build=False):
    """The @-source of one guide (windows, mac, linux, ios), ready to parse:
    only its lines, its words, and its command reference."""
    global V, P
    P = dict(platforms()[name])
    V = version or platform_version(P)
    if store_is_this_build and "store_build" in P:
        # the copy that ships inside a web build: that build has every
        # tool the guide lists, so nothing is marked "Next update"
        P["store_build"] = V
    flags = set(P.get("flags", []))
    src = open(os.path.join(HERE, P["source"]), encoding="utf-8").read()
    src = for_platform(src, flags, V)
    bad = newer_tags(src, V)
    if bad:
        raise SystemExit(
            f"{name} guide (version {V}) has features from a later version:\n"
            + "\n".join(f"  line {n}: ({v}) {t}" for n, v, t in bad)
            + "\nPut [" + bad[0][1] + "] in front of the line, or {{"
            + bad[0][1] + "|...}} around the words.")
    if P.get("menus"):
        path, mv = menus_file(V)
        if path:
            src += "\n\n" + command_reference(
                path, mac="mac" in flags, skip=P.get("menu_skip", ()))
    return src


def build(name, out, version=None, store_is_this_build=False):
    """One guide's PDF. Returns its page count."""
    global WORK
    import pypdf
    src = source(name, version, store_is_this_build)
    body, toc = parse(src)
    with tempfile.TemporaryDirectory() as WORK:
        pages = {}
        for _ in range(4):
            hp = os.path.join(WORK, "body.html")
            open(hp, "w", encoding="utf-8").write(page_html(body, toc, pages))
            render(hp, os.path.join(WORK, "body.pdf"))
            new = heading_pages(os.path.join(WORK, "body.pdf"), toc)
            if new == pages:
                break
            pages = new
        cp = os.path.join(WORK, "cover.html")
        open(cp, "w", encoding="utf-8").write(
            COVER.replace("{V}", V).replace("{LOGO}", _logo_uri())
            .replace("{PUBLISHER}", PUBLISHER)
            .replace("{YEAR}", str(datetime.date.today().year))
            .replace("{SUB}", html.escape(P["subtitle"]))
            .replace("{COVERS}", html.escape(
                P.get("covers", "Covers QuantiSheet through version {V}")
                .replace("{V}", V).replace("{STORE}", P.get("store_build", "")))))
        render(cp, os.path.join(WORK, "cover.pdf"), with_footer=False)
        w = pypdf.PdfWriter()
        w.append(os.path.join(WORK, "cover.pdf"))
        b = pypdf.PdfReader(os.path.join(WORK, "body.pdf"))
        for p in b.pages[1:]:
            w.add_page(p)
        linked = link_contents(w, pages)
        # bookmarks
        parent = None
        w.add_outline_item("Contents", 1)
        for lvl, title, hid in toc:
            t = html.unescape(re.sub(r"<.+?>", "", inline(title)))
            if hid not in pages:
                continue
            if lvl == 1:
                parent = w.add_outline_item(t, pages[hid] - 1)
            else:
                w.add_outline_item(t, pages[hid] - 1, parent=parent)
        w.add_metadata({
            "/Title": f"QuantiSheet {P.get('title', 'Features and How-To Guide')}"
                      f" (Version {V})",
            "/Author": "QuantiSheet"})
        w.page_mode = "/UseOutlines"
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        with open(out, "wb") as f:
            w.write(f)
        n = len(w.pages)
    print(f"{name}: version {V}, {n} pages, {linked} contents links -> {out}")
    return n


def build_all(out_dir):
    made = {}
    for name, p in platforms().items():
        out = os.path.join(out_dir, p["file"])
        build(name, out)
        made[name] = out
    return made


def check():
    """Every guide's source reads, with nothing from a later version."""
    for name in platforms():
        body, toc = parse(source(name))
        print(f"{name}: version {V}, {len(toc)} contents rows, ok")


def main(argv):
    if len(argv) == 1 and argv[0] == "check":
        return check()
    if len(argv) != 2:
        raise SystemExit(__doc__)
    what, out = argv
    if what == "all":
        build_all(out)
    elif what in platforms():
        build(what, out)
    elif re.fullmatch(r"\d+(\.\d+)+", what):
        build("windows", out, version=what)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
