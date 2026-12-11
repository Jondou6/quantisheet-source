"""Client Page (Dec 10, Jon: "i want them all built" - the competitor
gap "a branded page of files a client opens, with answers built in").

One folder to hand a client: index.html with the company's name, logo
and colour, the job's files beside it, a search box that looks through
the words of every PDF and jumps to the page, and the questions and
answers the contractor chose to put on it. The page is one plain file:
it asks nothing of the internet and nothing is hosted - the folder (or
its zip) is sent or shared the way any file is.

The search finds words; it is not an AI. Answers on the page are the
ones typed in (a checked Question Set report pastes straight in).
No Qt here.
"""
import base64
import datetime
import html
import json
import os
import re
import shutil
import zipfile
from urllib.parse import quote

INDEX = "index.html"
FILES_DIR = "files"
PAGE_CHARS = 6000            # words kept per page for the search
INDEX_CHARS = 6_000_000      # and for the whole page
LOGO_BYTES = 1_500_000
MAX_FILES = 300
DEFAULT_COLOR = "#1f4e79"
LOGO_TYPES = {".png": "image/png", ".jpg": "image/jpeg",
              ".jpeg": "image/jpeg", ".gif": "image/gif"}


class ClientPageError(Exception):
    pass


def color(value):
    """A safe #rrggbb (anything else gives the default)."""
    v = str(value or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", v):
        return v.lower()
    if re.fullmatch(r"#[0-9a-fA-F]{3}", v):
        return "#" + "".join(c * 2 for c in v[1:]).lower()
    return DEFAULT_COLOR


def safe_name(name, taken):
    """A file name that is safe in a folder and a link, and not used yet."""
    base = os.path.basename(str(name or "")).strip() or "file"
    base = re.sub(r'[\x00-\x1f<>:"/\\|?*]', "_", base).strip(". ") or "file"
    stem, ext = os.path.splitext(base)
    stem = stem[:120] or "file"
    out, n = stem + ext, 2
    while out.lower() in taken:
        out = f"{stem} ({n}){ext}"
        n += 1
    taken.add(out.lower())
    return out


def parse_answers(text):
    """Typed questions and answers -> [{q, a}]. A block is a question line
    then its answer lines; a blank line starts the next. "Q:"/"A:" and
    list numbers are taken off. A question with no answer is left out."""
    out = []
    for block in re.split(r"\n\s*\n", str(text or "").replace("\r", "")):
        lines = [l.strip() for l in block.split("\n") if l.strip()]
        if len(lines) < 2:
            continue
        q = re.sub(r"^(?:\d+[.)]\s*|[-*•]\s*)?(?:Q(?:uestion)?\s*[:.]\s*)?",
                   "", lines[0], flags=re.I).strip()
        rest = [re.sub(r"^A(?:nswer)?[^:\n]{0,40}:\s*", "", l, count=1,
                       flags=re.I) if i == 0 else l
                for i, l in enumerate(lines[1:])]
        a = "\n".join(x for x in rest if x).strip()
        if q and a:
            out.append({"q": q, "a": a})
    return out


def _size(n):
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.1f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n} bytes"


def _pdf_pages(path, room):
    """(page count, [[page number, text], ...], note). Text is cut to what
    there is room for; a locked or broken PDF is listed without words."""
    import fitz
    try:
        doc = fitz.open(path)
    except Exception:
        return 0, [], "could not be read for searching"
    try:
        if doc.needs_pass:
            return 0, [], "password protected, not searchable"
        pages, used, cut = [], 0, False
        for i in range(doc.page_count):
            if used >= room:
                cut = True
                break
            try:
                t = " ".join(doc[i].get_text("text").split())
            except Exception:
                t = ""
            if not t:
                continue
            t = t[:min(PAGE_CHARS, room - used)]
            used += len(t)
            pages.append([i + 1, t])
        note = ""
        if cut:
            note = "only the first pages are searchable"
        elif not pages and doc.page_count:
            note = "no words to search (a scan without OCR)"
        return doc.page_count, pages, note
    finally:
        doc.close()


def _logo(path):
    p = str(path or "").strip()
    kind = LOGO_TYPES.get(os.path.splitext(p)[1].lower())
    if not p or not kind or not os.path.isfile(p):
        return ""
    if os.path.getsize(p) > LOGO_BYTES:
        return ""
    with open(p, "rb") as f:
        return f"data:{kind};base64," + base64.b64encode(f.read()).decode()


def _json(data):
    """JSON that is safe inside a <script> block."""
    return (json.dumps(data, ensure_ascii=False, separators=(",", ":"))
            .replace("<", "\\u003c").replace(">", "\\u003e")
            .replace("&", "\\u0026").replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029"))


def _e(text):
    return html.escape(str(text or ""), quote=True)


def _web(url):
    u = str(url or "").strip()
    if not u:
        return ""
    if not re.match(r"^https?://", u, re.I):
        u = "https://" + u
    return u if re.fullmatch(r"https?://[^\s<>\"']+", u, re.I) else ""


CSS = """
:root{--c:%(color)s}
*{box-sizing:border-box}
body{margin:0;font:16px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,
Helvetica,Arial,sans-serif;color:#1c2430;background:#f4f5f7}
header{background:var(--c);color:#fff;padding:22px 20px}
.in{max-width:900px;margin:0 auto}
header .in{display:flex;gap:18px;align-items:center;flex-wrap:wrap}
header img{max-height:64px;max-width:220px;background:#fff;
border-radius:6px;padding:6px}
header h1{margin:0;font-size:24px;line-height:1.2}
header p{margin:2px 0 0;opacity:.92}
main{padding:20px}
section{background:#fff;border:1px solid #dfe3e8;border-radius:10px;
padding:16px 18px;margin:0 0 16px}
h2{font-size:18px;margin:0 0 10px;color:var(--c)}
.note{white-space:pre-wrap}
label{display:block;margin:0 0 8px}
ul.files{list-style:none;margin:0;padding:0}
ul.files li{padding:10px 0;border-top:1px solid #eceff3;display:flex;
gap:12px;align-items:baseline;flex-wrap:wrap}
ul.files li:first-child{border-top:0}
ul.files a{font-weight:600;color:var(--c);word-break:break-word}
.dim{color:#5b6675;font-size:14px}
input[type=search]{width:100%%;font:inherit;padding:11px 12px;
border:1px solid #b9c1cc;border-radius:8px}
input[type=search]:focus{outline:3px solid var(--c);outline-offset:1px}
#hits{margin-top:10px}
.hit{padding:9px 0;border-top:1px solid #eceff3}
.hit a{color:var(--c);font-weight:600}
.hit mark{background:#ffe58a;padding:0 1px}
dl{margin:0}
dt{font-weight:600;margin-top:12px}
dt:first-child{margin-top:0}
dd{margin:4px 0 0;white-space:pre-wrap}
footer{max-width:900px;margin:0 auto;padding:0 20px 28px;color:#5b6675;
font-size:14px}
footer a{color:inherit}
@media (prefers-color-scheme:dark){
body{background:#14181d;color:#e6e9ee}
section{background:#1c2229;border-color:#2e3742}
ul.files li,.hit{border-color:#2e3742}
ul.files a,.hit a,h2{color:#9cc4ee}
.dim,footer{color:#9aa5b3}
input[type=search]{background:#14181d;color:inherit;border-color:#4a5563}
.hit mark{background:#7a6400;color:#fff}}
@media print{header{color:#000;background:none;border-bottom:2px solid
#000}#find{display:none}}
"""

JS = """
(function(){
var D=JSON.parse(document.getElementById('qs-index').textContent);
var box=document.getElementById('q'),out=document.getElementById('hits');
function esc(s){return s.replace(/[&<>"]/g,function(c){return{'&':'&amp;',
'<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function words(s){return s.toLowerCase().split(/\\s+/).filter(Boolean)}
function snip(t,low,w){var i=low.indexOf(w[0]);var a=Math.max(0,i-70),
b=Math.min(t.length,i+150);var s=(a?'\\u2026':'')+t.slice(a,b)+
(b<t.length?'\\u2026':'');var h=esc(s);
w.forEach(function(x){var r=new RegExp(esc(x).replace(
/[.*+?^${}()|[\\]\\\\]/g,'\\\\$&'),'gi');
h=h.replace(r,function(m){return'<mark>'+m+'</mark>'})});return h}
function run(){var w=words(box.value);out.innerHTML='';
if(!w.length)return;var n=0,html='';
for(var f=0;f<D.length&&n<200;f++){var p=D[f].pages;
for(var i=0;i<p.length&&n<200;i++){var t=p[i][1],low=t.toLowerCase();
if(w.every(function(x){return low.indexOf(x)>=0})){n++;
html+='<div class="hit"><a href="'+D[f].href+'#page='+p[i][0]+
'" target="_blank" rel="noopener">'+esc(D[f].name)+', page '+p[i][0]+
'</a><div>'+snip(t,low,w)+'</div></div>'}}}
out.innerHTML=n?('<div class="dim">'+(n>=200?'The first 200 pages':
n+(n==1?' page':' pages'))+' with these words</div>'+html):
'<div class="dim">Nothing found. Try fewer or different words.</div>'}
var t;box.addEventListener('input',function(){clearTimeout(t);
t=setTimeout(run,150)});
})();
"""


def page_html(project, company, files, index, note="", answers=None,
              tint=DEFAULT_COLOR, logo="", today=None):
    """The whole index.html as text."""
    c = company or {}
    today = today or datetime.date.today()
    name = str(c.get("name", "") or "").strip()
    title = str(project or "").strip() or "Project files"
    head = []
    if logo:
        head.append(f'<img src="{logo}" alt="{_e(name)} logo">')
    head.append(f"<div><h1>{_e(title)}</h1>"
                + (f"<p>{_e(name)}</p>" if name else "") + "</div>")
    parts = []
    if str(note or "").strip():
        parts.append(f'<section><div class="note">{_e(note.strip())}</div>'
                     "</section>")
    searchable = any(f["pages"] for f in index)
    if searchable:
        parts.append(
            '<section id="find"><h2>Find something</h2>'
            '<label class="dim" for="q">Type a word or two. It looks '
            "through the words in the PDFs below and opens the page. It "
            "finds words; it does not answer questions.</label>"
            '<input type="search" id="q" autocomplete="off" '
            'placeholder="warranty, door hardware, paint colour">'
            '<div id="hits" aria-live="polite"></div></section>')
    if answers:
        rows = "".join(f"<dt>{_e(a['q'])}</dt><dd>{_e(a['a'])}</dd>"
                       for a in answers)
        parts.append("<section><h2>Questions and answers</h2>"
                     f"<dl>{rows}</dl></section>")
    rows = []
    for f in files:
        bits = []
        if f["page_count"]:
            bits.append(f"{f['page_count']} page"
                        + ("" if f["page_count"] == 1 else "s"))
        bits.append(_size(f["size"]))
        if f["note"]:
            bits.append(f["note"])
        rows.append(f'<li><a href="{_e(f["href"])}" target="_blank" '
                    f'rel="noopener">{_e(f["name"])}</a>'
                    f'<span class="dim">{_e(", ".join(bits))}</span></li>')
    parts.append(f"<section><h2>Files ({len(files)})</h2>"
                 f'<ul class="files">{"".join(rows)}</ul></section>')
    contact = []
    for k in ("address", "phone"):
        if str(c.get(k, "") or "").strip():
            contact.append(_e(" ".join(str(c[k]).split())))
    mail = str(c.get("email", "") or "").strip()
    if re.fullmatch(r"[^\s<>\"'@]+@[^\s<>\"'@]+", mail):
        contact.append(f'<a href="mailto:{_e(mail)}">{_e(mail)}</a>')
    web = _web(c.get("website"))
    if web:
        contact.append(f'<a href="{_e(web)}" rel="noopener">'
                       f'{_e(str(c.get("website")).strip())}</a>')
    if str(c.get("license", "") or "").strip():
        contact.append("License " + _e(c["license"]))
    foot = ((f"<p>{_e(name)}" + (" · " if name and contact else "")
             + " · ".join(contact) + "</p>") if (name or contact) else "")
    foot += (f"<p>Put together {today.strftime('%B')} {today.day}, "
             f"{today.year} with QuantiSheet. This page works without "
             "the internet; keep it in the same folder as its files.</p>")
    return (
        "<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\">"
        '<meta name="viewport" content="width=device-width,'
        'initial-scale=1"><meta name="referrer" content="no-referrer">'
        f"<title>{_e(title)}" + (f" - {_e(name)}" if name else "")
        + f"</title><style>{CSS % {'color': color(tint)}}</style></head>"
        f'<body><header><div class="in">{"".join(head)}</div></header>'
        f'<main><div class="in">{"".join(parts)}</div></main>'
        f"<footer>{foot}</footer>"
        + (f'<script type="application/json" id="qs-index">{_json(index)}'
           f"</script><script>{JS}</script>" if searchable else "")
        + "</body></html>\n")


def build(out_dir, files, project="", note="", answers=None, tint=None,
          company=None, make_zip=True, progress=None, today=None):
    """Make the client folder. `files` are paths (PDFs get searched, any
    other file is just listed). `answers` is [{q, a}] or typed text.
    Returns {folder, index, zip, files, searchable_pages, skipped}.
    progress(i, n, name) may return False to stop (ClientPageError)."""
    paths, seen = [], set()
    for p in files or []:
        p = os.path.abspath(str(p))
        if p.lower() not in seen:
            seen.add(p.lower())
            paths.append(p)
    skipped = [p for p in paths if not os.path.isfile(p)]
    paths = [p for p in paths if os.path.isfile(p)]
    if not paths:
        raise ClientPageError("Add at least one file for the client.")
    if len(paths) > MAX_FILES:
        raise ClientPageError(f"That is {len(paths)} files; a client page "
                              f"holds up to {MAX_FILES}.")
    out_dir = os.path.abspath(str(out_dir))
    if os.path.exists(out_dir) and (not os.path.isdir(out_dir)
                                    or os.listdir(out_dir)):
        raise ClientPageError("Choose a new or empty folder for the client "
                              "page, so nothing already there is mixed in.")
    for p in paths:
        if os.path.commonpath([out_dir, p]) == out_dir:
            raise ClientPageError("The client page folder cannot be a "
                                  "folder the files are already in.")
    if isinstance(answers, str):
        answers = parse_answers(answers)
    answers = [{"q": str(a["q"]), "a": str(a["a"])} for a in answers or []
               if a.get("q") and a.get("a")]
    fdir = os.path.join(out_dir, FILES_DIR)
    os.makedirs(fdir, exist_ok=True)
    taken, listed, index, room = set(), [], [], INDEX_CHARS
    for i, p in enumerate(paths):
        if progress and progress(i, len(paths),
                                 os.path.basename(p)) is False:
            shutil.rmtree(out_dir, ignore_errors=True)
            raise ClientPageError("Stopped. Nothing was made.")
        name = safe_name(os.path.basename(p), taken)
        dest = os.path.join(fdir, name)
        shutil.copyfile(p, dest)
        href = FILES_DIR + "/" + quote(name)
        count, pages, why = 0, [], ""
        if name.lower().endswith(".pdf"):
            count, pages, why = _pdf_pages(dest, room)
            room -= sum(len(t) for _n, t in pages)
        listed.append({"name": name, "href": href, "page_count": count,
                       "size": os.path.getsize(dest), "note": why,
                       "source": p})
        index.append({"name": name, "href": href, "pages": pages})
    c = dict(company or {})
    text = page_html(project, c, listed, index, note=note, answers=answers,
                     tint=tint or DEFAULT_COLOR, logo=_logo(c.get("logo")),
                     today=today)
    index_path = os.path.join(out_dir, INDEX)
    with open(index_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    zpath = ""
    if make_zip:
        zpath = out_dir.rstrip("/\\") + ".zip"
        top = os.path.basename(out_dir.rstrip("/\\")) or "client-page"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(index_path, f"{top}/{INDEX}")
            for item in listed:
                z.write(os.path.join(fdir, item["name"]),
                        f"{top}/{FILES_DIR}/{item['name']}")
    return {"folder": out_dir, "index": index_path, "zip": zpath,
            "files": listed, "skipped": skipped, "answers": len(answers),
            "searchable_pages": sum(len(x["pages"]) for x in index)}
