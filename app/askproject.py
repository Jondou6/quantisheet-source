"""Ask the Project (Nov 23, Jon: features like our competitors', built
ourselves). A question in plain words is answered from the job's own
papers: the open PDF (specs or drawings) and the Project Center records -
RFIs, submittals, daily logs, meetings and issues. The best-matching
passages are found here by word matching (no AI needed); when the AI on
this PC (Ollama) is running it writes a short answer from those passages
only, citing them by number. Nothing leaves the PC.

    chunks = sources(doc, store)          -> [{"ref", "where", "text"}]
    hits = search(question, chunks, k)    -> best chunks, best first
    out = answer(question, chunks, ask)   -> {"answer", "hits", "ai"}
"""
import math
import re
from collections import Counter

CHUNK = 700                 # characters per passage
AI_CHARS = 6000             # passages sent to the local AI
STOP = set("""a an and are as at be by can do does for from has have how i
in into is it its may must of on or our shall should that the their there
these this to was we what when where which who will with would you your
any all about please tell me give show list find much many""".split())

RECORDS = (("rfi", "RFI", ("subject", "question", "suggestion", "answer",
                           "spec", "drawing", "location", "status")),
           ("submittal", "Submittal", ("title", "spec", "type", "status",
                                       "description")),
           ("daily", "Daily log", ("date", "work", "safety",
                                   "inspections_note")),
           ("meeting", "Meeting", ("title", "date", "notes", "minutes",
                                   "items")),
           ("issue", "Issue", ("title", "description", "status",
                               "resolution")))


def _words(text):
    out = []
    for w in re.findall(r"[a-z0-9][a-z0-9'\-./]*", (text or "").lower()):
        w = w.strip("'.-/")
        if not w or w in STOP:
            continue
        for suf in ("ings", "ing", "ies", "es", "ed", "s"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[:-len(suf)] + ("y" if suf == "ies" else "")
                break
        out.append(w)
    return out


def _split(text, size=CHUNK):
    text = re.sub(r"\s+", " ", text or "").strip()
    if len(text) <= size:
        return [text] if text else []
    parts, cur = [], ""
    for s in re.split(r"(?<=[.;:])\s+", text):
        if len(cur) + len(s) > size and cur:
            parts.append(cur.strip())
            cur = ""
        cur += s + " "
    if cur.strip():
        parts.append(cur.strip())
    return parts


def _flat(v):
    if isinstance(v, list):
        return " ".join(_flat(x) for x in v)
    if isinstance(v, dict):
        return " ".join(_flat(x) for x in v.values())
    return "" if v is None else str(v)


def sources(doc=None, store=None, doc_name=""):
    """Passages to search: each page of the open PDF in pieces, and each
    Project Center record."""
    chunks = []
    if doc is not None:
        for p in range(doc.page_count):
            try:
                t = doc[p].get_text() or ""
            except Exception:                             # noqa: BLE001
                continue
            for piece in _split(t):
                chunks.append({"ref": ("page", p),
                               "where": f"{doc_name or 'PDF'} p. {p + 1}",
                               "text": piece})
    if store is not None:
        for coll, label, keys in RECORDS:
            try:
                recs = store.list(coll)
            except Exception:                             # noqa: BLE001
                continue
            for r in recs:
                no = r.get("_no") or r.get("number") or r.get("_n") or ""
                body = " ".join(f"{k}: {_flat(r.get(k))}" for k in keys
                                if _flat(r.get(k)).strip())
                for piece in _split(body, CHUNK * 2):
                    chunks.append({"ref": (coll, r.get("_id") or r.get("id")),
                                   "where": f"{label} {no}".strip(),
                                   "text": piece})
    for c in chunks:
        c["_w"] = Counter(_words(c["text"]))
    return chunks


# ---- a whole job folder ----------------------------------------------------

FOLDER_TYPES = (".pdf", ".txt", ".md")
MAX_FILES = 3000
MAX_FILE_MB = 400


def _cache_path(folder):
    import hashlib
    import os
    from . import settings
    key = hashlib.sha1(os.path.abspath(folder).lower().encode(
        "utf-8")).hexdigest()[:16]
    return os.path.join(settings.DIR, "ask_cache", key + ".json")


def _file_pages(path):
    """The text of each page of a PDF (one "page" for a text file)."""
    if path.lower().endswith(".pdf"):
        import fitz
        out = []
        d = fitz.open(path)
        try:
            if d.needs_pass:
                return None
            for p in range(d.page_count):
                try:
                    out.append(d[p].get_text() or "")
                except Exception:                         # noqa: BLE001
                    out.append("")
        finally:
            d.close()
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        return [f.read(2_000_000)]


def folder_files(folder):
    """The files of the folder (and its sub-folders) that can be read,
    sorted, as paths relative to it."""
    import os
    out = []
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if not d.startswith((".", "~")))
        for n in sorted(names):
            if n.lower().endswith(FOLDER_TYPES) and not n.startswith("~"):
                out.append(os.path.relpath(os.path.join(root, n), folder))
            if len(out) >= MAX_FILES:
                return out
    return out


def folder_sources(folder, progress=None, cancelled=None, use_cache=True):
    """(chunks, report) for every PDF and text file under `folder`. Text
    is read once and remembered on this computer (by file date and size),
    so asking again is quick and only changed files are read again.
    report = {"files", "pages", "skipped": [(name, why)], "no_text": n}.
    Nothing is uploaded anywhere."""
    import json
    import os
    cache = {}
    cpath = _cache_path(folder)
    if use_cache:
        try:
            with open(cpath, encoding="utf-8") as f:
                cache = json.load(f)
        except (OSError, ValueError):
            cache = {}
    files = folder_files(folder)
    chunks, fresh = [], {}
    report = {"files": 0, "pages": 0, "skipped": [], "no_text": 0}
    for i, rel in enumerate(files):
        if cancelled and cancelled():
            break
        if progress:
            progress(i, len(files), rel)
        path = os.path.join(folder, rel)
        try:
            st = os.stat(path)
        except OSError as e:
            report["skipped"].append((rel, str(e)))
            continue
        if st.st_size > MAX_FILE_MB * 1024 * 1024:
            report["skipped"].append((rel, f"over {MAX_FILE_MB} MB"))
            continue
        stamp = [int(st.st_mtime), st.st_size]
        hit = cache.get(rel)
        if isinstance(hit, dict) and hit.get("stamp") == stamp:
            pages = hit.get("pages")
        else:
            try:
                pages = _file_pages(path)
            except Exception as e:                        # noqa: BLE001
                report["skipped"].append((rel, f"couldn't be read ({e})"))
                continue
            if pages is None:
                report["skipped"].append((rel, "has a password"))
                continue
        fresh[rel] = {"stamp": stamp, "pages": pages}
        report["files"] += 1
        report["pages"] += len(pages)
        if not any((t or "").strip() for t in pages):
            report["no_text"] += 1       # a scan: nothing to search
        for p, t in enumerate(pages):
            where = rel.replace(os.sep, "/")
            if path.lower().endswith(".pdf"):
                where += f" p. {p + 1}"
            for piece in _split(t):
                chunks.append({"ref": ("file", path, p), "where": where,
                               "text": piece,
                               "_w": Counter(_words(piece))})
    if use_cache and not (cancelled and cancelled()):
        try:
            os.makedirs(os.path.dirname(cpath), exist_ok=True)
            tmp = cpath + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(fresh, f)
            os.replace(tmp, cpath)
        except OSError:
            pass
    return chunks, report


def folder_report_text(report):
    t = (f"{report['files']} file(s), {report['pages']} page(s) read from "
         "the folder.")
    if report["no_text"]:
        t += (f" {report['no_text']} have no text to search (scans): run "
              "OCR on them first.")
    if report["skipped"]:
        t += (f" {len(report['skipped'])} skipped: "
              + "; ".join(f"{n} ({why})" for n, why in
                          report["skipped"][:5])
              + ("; ..." if len(report["skipped"]) > 5 else "") + ".")
    return t


def search(question, chunks, k=6):
    """The passages that best match the question (BM25 word scoring, plus
    a bonus for the question's words appearing together)."""
    q = _words(question)
    if not q or not chunks:
        return []
    n = len(chunks)
    avg = sum(sum(c["_w"].values()) for c in chunks) / n or 1
    df = Counter()
    for c in chunks:
        for w in set(q):
            if w in c["_w"]:
                df[w] += 1
    scored = []
    for c in chunks:
        tf, ln, s = c["_w"], sum(c["_w"].values()) or 1, 0.0
        for w in set(q):
            if w not in tf:
                continue
            idf = math.log(1 + (n - df[w] + 0.5) / (df[w] + 0.5))
            s += idf * tf[w] * 2.2 / (tf[w] + 1.2 * (0.25 + 0.75 * ln / avg))
        if s <= 0:
            continue
        low = c["text"].lower()
        for a, b in zip(q, q[1:]):
            if re.search(re.escape(a) + r"\w*\W+(?:\w+\W+){0,2}" +
                         re.escape(b), low):
                s += 1.0
        scored.append((s, c))
    scored.sort(key=lambda x: -x[0])
    return [dict(c, score=round(s, 3)) for s, c in scored[:k]]


def prompt(question, hits):
    src, n = [], 0
    for i, h in enumerate(hits, 1):
        t = f"[{i}] ({h['where']}) {h['text']}"
        if n + len(t) > AI_CHARS:
            break
        src.append(t)
        n += len(t)
    return ("You answer questions about a construction project using ONLY "
            "the numbered sources below (from the project's specifications, "
            "drawings and records). Answer in 1 to 4 sentences and cite the "
            "sources you used like [1] or [2]. If the sources don't answer "
            "the question, say: Not found in the project documents. Do not "
            "guess and do not add numbers that are not in the sources.\n\n"
            "SOURCES:\n" + "\n".join(src) + f"\n\nQUESTION: {question}\n"
            "ANSWER:")


def answer(question, chunks, ask=None, use_ai=True, k=6):
    """{"answer": text or "", "hits": passages, "ai": bool, "error"}."""
    hits = search(question, chunks, k)
    out = {"answer": "", "hits": hits, "ai": False, "error": ""}
    if not hits:
        out["answer"] = "Nothing in the project documents matches that."
        return out
    if not use_ai:
        return out
    if ask is None:
        from .ai import review

        def ask(pr):
            return review.stream(pr, num_ctx=4096, num_predict=220)
    try:
        text = re.sub(r"\s+", " ", ask(prompt(question, hits)) or "").strip()
    except Exception as e:                                # noqa: BLE001
        out["error"] = str(e)
        return out
    # a citation to a source that wasn't given is dropped, not trusted
    text = re.sub(r"\[(\d+)\]", lambda m: m.group(0)
                  if 1 <= int(m.group(1)) <= len(hits) else "", text)
    # a model that answered with sources sometimes adds "Not found..." at
    # the end as well - keep the answer, drop the contradiction
    if re.search(r"\[\d+\]", text):
        text = re.sub(r"\s*Not found in the project documents\.?\s*$", "",
                      text).strip()
    out.update(answer=text, ai=True)
    return out
