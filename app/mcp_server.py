"""QuantiSheet as an MCP server (plan item 7): Cloud AI and other AI
assistants that speak the Model Context Protocol can read drawings,
markups, takeoff quantities and the price database through QuantiSheet.

Start it from the assistant's settings with the command

    QuantiSheet.exe mcp [--folder C:\\Jobs] [--folder D:\\Bids]

(or `python quantisheet.py mcp ...` from source). It talks JSON-RPC over
its standard input and output, one message per line, the way MCP's stdio
transport does - there is no network port, so nothing outside the PC can
reach it, and the assistant reaches only what it asks for here.

What it can do. Started as above it only reads; it never changes a
file:
  pdf_info              pages, sheet sizes, title, markup and takeoff counts
  search_text           find words in a PDF, with the page and a snippet
  page_text             the text of one page
  list_markups          every markup: kind, subject, comment, author,
                        status, page
  takeoff_quantities    measured quantities grouped the way the Takeoff
                        panel groups them (subject, kind, unit), with totals
  search_prices         items in the price database (cost books)
  find_text             where words are on the pages (for placing a markup)
  page_lines            one page's lines of text with their positions

Started with --allow-changes (Dec 10: the AI can change the job, the
competitor review's gap 2) it can also:
  make_changes          add notes, text, clouds and other shapes, draw
                        measurements, count tags or symbols across the
                        sheets, add priced estimate lines (Dec 20), edit
                        or delete markups, name sheets and set scales
                        (app/aichange.py has the list)
  list_changes          what the AI has changed in a PDF, newest first
  undo_change           take one of those changes back out of the file

Every change is saved into the PDF with the AI as its author, logged for
Review > AI Changes in QuantiSheet, and can be undone from there or with
undo_change. A measurement the AI draws waits for a person to accept it
and is in no total until then.

Dec 29 (gap 7): open_pdfs lists the PDFs open in QuantiSheet, and a call
for one of them (or with no path: the one the person is looking at) goes
to the running window through the live link (app/ai_live.py), when the
person has ticked "Let AI apps work on the PDFs open here" in Review >
Connect AI Apps (app/ai_connect.py writes this command into the AI apps'
settings). There it reads the document as it is on screen and makes the
changes in the window, as Ask AI to Make Changes does. Without the live
link a PDF that is open in QuantiSheet is not changed (the open window
would write over it); the person types the request in that window
instead. A PDF the person has open may be read and changed even when it
is outside the --folder folders: they chose to open it.

--folder limits it to PDFs under those folders (any number). Without one
it reads any PDF path the assistant names, as the person running it
could. The IT department's DisableAI policy turns it off.
"""
import json
import re
import logging
import os
import sys

from . import __version__

log = logging.getLogger(__name__)

PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
SERVER_NAME = "quantisheet"
MAX_PDF = 2 * 1024 ** 3          # a very large drawing set
MAX_TEXT = 20000                 # characters of one page's text
MAX_LINE = 4 * 1024 * 1024       # one request


FIGURES = ("The figures in `did` are QuantiSheet's own (the user sees the "
           "same words in Review > AI Changes): quote them as they are.")


class ToolError(ValueError):
    """A problem the assistant should be told about (isError result)."""


# ---- the tools ---------------------------------------------------------------

def _schema(props, required=()):
    return {"type": "object", "properties": props,
            "required": list(required), "additionalProperties": False}


PATH = {"type": "string",
        "description": "Full path of a PDF file on this computer. Leave "
                       "it out for the PDF the user is looking at in "
                       "QuantiSheet (see open_pdfs)."}

OPEN_PDFS = {
    "name": "open_pdfs",
    "description": "The PDFs open in QuantiSheet right now: path, pages, "
                   "the page shown, which one the user is looking at and "
                   "whether it has unsaved changes. The other tools work "
                   "on an open PDF as it is on screen (unsaved markups "
                   "included), and changes to it appear there at once. "
                   "Leave path out to use the one the user is looking at.",
    "inputSchema": _schema({})}

TOOLS = [
    OPEN_PDFS,
    {"name": "pdf_info",
     "description": "Pages, sheet sizes, title, and how many markups and "
                    "takeoff measurements a PDF has.",
     "inputSchema": _schema({"path": PATH})},
    {"name": "search_text",
     "description": "Find a word or phrase in a PDF (case does not "
                    "matter). Returns page numbers (from 1) and a "
                    "snippet of the text around each hit.",
     "inputSchema": _schema({
         "path": PATH,
         "query": {"type": "string", "minLength": 1},
         "max_results": {"type": "integer", "minimum": 1,
                         "maximum": 500, "default": 50}},
         ["query"])},
    {"name": "page_text",
     "description": "The text of one page of a PDF (pages count from 1). "
                    "Long pages are cut at 20,000 characters.",
     "inputSchema": _schema({"path": PATH,
                             "page": {"type": "integer", "minimum": 1}},
                            ["page"])},
    {"name": "list_markups",
     "description": "Every markup in a PDF: page, kind, subject, comment, "
                    "author and review status. Optionally one page.",
     "inputSchema": _schema({"path": PATH,
                             "page": {"type": "integer", "minimum": 1}})},
    {"name": "takeoff_quantities",
     "description": "The takeoff measurements in a PDF made with "
                    "QuantiSheet, grouped by subject, kind and unit, with "
                    "totals. Measurements still waiting for review are "
                    "listed apart and left out of the totals.",
     "inputSchema": _schema({"path": PATH})},
    {"name": "find_text",
     "description": "Where a word or phrase is on the pages of a PDF: the "
                    "page and the rectangle [x0, y0, x1, y1] in points "
                    "from the page's top-left corner. Use it to place a "
                    "markup.",
     "inputSchema": _schema({
         "path": PATH,
         "query": {"type": "string", "minLength": 1},
         "page": {"type": "integer", "minimum": 1}}, ["query"])},
    {"name": "page_lines",
     "description": "One page's lines of text with where each is: [x0, y0, "
                    "x1, y1, text], in points from the page's top-left "
                    "corner, plus the page's size and takeoff scale.",
     "inputSchema": _schema({"path": PATH,
                             "page": {"type": "integer", "minimum": 1}},
                            ["page"])},
    {"name": "search_prices",
     "description": "Search the price database (cost books) by words in "
                    "the code or description. Returns unit, material, "
                    "labor, equipment and subcontract prices.",
     "inputSchema": _schema({
         "query": {"type": "string", "minLength": 1},
         "limit": {"type": "integer", "minimum": 1, "maximum": 200,
                   "default": 25}}, ["query"])},
]


def _change_tools():
    from . import aichange
    return [
        {"name": "make_changes",
         "description": "Change a PDF for the user: add notes, text and "
                        "shapes, draw takeoff measurements, count every "
                        "tag or symbol across the sheets, put priced lines "
                        "on the estimate, edit or delete markups, name "
                        "sheets, set scales. Only make "
                        "changes the user asked for. The changes are "
                        "saved into the file (or, for a PDF open in "
                        "QuantiSheet, made in the open window, where the "
                        "user sees them at once and saves them), logged, "
                        "and can be undone "
                        "with undo_change; tell the user what was changed "
                        "and that Review > AI Changes in QuantiSheet lists "
                        "and undoes it. Measurements wait for the user to "
                        "accept them in QuantiSheet. Each line of the "
                        "result's `did` is QuantiSheet's own wording with "
                        "its own figures (lengths, areas, counts): when "
                        "you report a quantity, give those figures, not "
                        "your own; the user sees the same words in AI "
                        "Changes. Set preview true to "
                        "check the changes without making them.\n\n"
                        + aichange.VOCABULARY,
         "inputSchema": _schema({
             "path": PATH,
             "changes": {"type": "array", "minItems": 1,
                         "maxItems": aichange.MAX_ACTIONS,
                         "items": {"type": "object"}},
             "request": {"type": "string",
                         "description": "What the user asked for, in "
                                        "their words (kept in the log)."},
             "preview": {"type": "boolean", "default": False}},
             ["changes"])},
        {"name": "list_changes",
         "description": "What the AI has changed in a PDF, newest first: "
                        "when, the request, each change, and whether it "
                        "was undone.",
         "inputSchema": _schema({"path": PATH})},
        {"name": "undo_change",
         "description": "Take one AI change back out of a PDF (the newest "
                        "one unless change_id names another from "
                        "list_changes).",
         "inputSchema": _schema({"path": PATH,
                                 "change_id": {"type": "string"}})},
    ]


class Server:
    def __init__(self, folders=(), allow_changes=False):
        self.folders = [os.path.normcase(os.path.realpath(f))
                        for f in folders]
        self.allow_changes = bool(allow_changes)
        self.client = ""             # the assistant's name, once it says
        self.tools = TOOLS + (_change_tools() if self.allow_changes else [])

    # -- files
    def _pdf_path(self, path):
        if not isinstance(path, str) or not path.strip():
            raise ToolError("Give the full path of a PDF file.")
        p = os.path.realpath(os.path.expanduser(path.strip()))
        if not p.lower().endswith(".pdf"):
            raise ToolError("Only PDF files can be read.")
        if self.folders:
            n = os.path.normcase(p)
            if not any(n == f or n.startswith(f.rstrip("\\/") + os.sep)
                       for f in self.folders):
                raise ToolError("That file is outside the folders this "
                                "QuantiSheet server was started with.")
        if not os.path.isfile(p):
            raise ToolError(f"No such file: {path}")
        if os.path.getsize(p) > MAX_PDF:
            raise ToolError("That file is too big to read here.")
        return p

    def _open(self, path):
        import fitz
        p = self._pdf_path(path)
        try:
            doc = fitz.open(p)
        except Exception:                                 # noqa: BLE001
            raise ToolError("That file can't be opened as a PDF.") from None
        if not doc.is_pdf:
            doc.close()
            raise ToolError("That file isn't a PDF.")
        if doc.needs_pass:
            doc.close()
            raise ToolError("That PDF needs a password. Open it in "
                            "QuantiSheet instead.")
        return doc

    @staticmethod
    def _page(doc, page):
        if not isinstance(page, int) or not 1 <= page <= doc.page_count:
            raise ToolError(f"Page must be 1 to {doc.page_count}.")
        return page - 1

    # -- tools
    def pdf_info(self, path=None):
        from . import annotate
        doc = self._open(path)
        try:
            sizes = {}
            markups = 0
            for pno, page in annotate.pages_of(doc):
                r = page.rect
                key = f"{r.width / 72:.1f} x {r.height / 72:.1f} in"
                sizes[key] = sizes.get(key, 0) + 1
                markups += sum(1 for _ in page.annots())
            takeoff = annotate.takeoff_items(doc)
            return {"file": os.path.basename(doc.name),
                    "pages": doc.page_count,
                    "title": (doc.metadata or {}).get("title") or "",
                    "page_sizes": sizes, "markups": markups,
                    "takeoff_measurements": len(takeoff)}
        finally:
            doc.close()

    def search_text(self, path=None, query="", max_results=50):
        q = (query or "").strip()
        if not q:
            raise ToolError("Give something to search for.")
        doc = self._open(path)
        hits = []
        try:
            low = q.lower()
            for pno in range(doc.page_count):
                try:
                    text = doc.load_page(pno).get_text()
                except Exception:                         # noqa: BLE001
                    continue
                t = text.lower()
                i = t.find(low)
                while i >= 0:
                    a, b = max(0, i - 60), min(len(text), i + len(q) + 60)
                    hits.append({"page": pno + 1, "snippet": " ".join(
                        text[a:b].split())})
                    if len(hits) >= max_results:
                        return {"query": q, "hits": hits, "more": True}
                    i = t.find(low, i + len(low))
            return {"query": q, "hits": hits, "more": False}
        finally:
            doc.close()

    def page_text(self, path=None, page=1):
        doc = self._open(path)
        try:
            pno = self._page(doc, page)
            text = doc.load_page(pno).get_text()
            return {"page": page, "text": text[:MAX_TEXT],
                    "cut": len(text) > MAX_TEXT}
        finally:
            doc.close()

    def list_markups(self, path=None, page=None):
        from . import aichange, annotate
        doc = self._open(path)
        try:
            only = None if page is None else self._page(doc, page)
            out = []
            for pno, pg in annotate.pages_of(doc):
                if only is not None and pno != only:
                    continue
                for a in pg.annots():
                    info = a.info or {}
                    subj = info.get("subject", "")
                    if annotate.is_label(doc, a):
                        continue
                    item = {"id": aichange.markup_id(pno, a),
                            "page": pno + 1, "kind": a.type[1],
                            "subject": subj,
                            "comment": info.get("content", ""),
                            "author": info.get("title", ""),
                            "status": annotate.status_of(doc, a) or "",
                            "rect": [round(x, 1) for x in a.rect]}
                    if subj.startswith(annotate.TAKEOFF + ":"):
                        # a measurement: its own subject is coded
                        parts = (subj.split(":", 5) + [""] * 6)[:6]
                        item["subject"] = parts[4] or item["comment"] or \
                            parts[1]
                        item["takeoff"] = {"kind": parts[1],
                                           "unit": parts[3]}
                        try:
                            item["takeoff"]["quantity"] = float(parts[2])
                        except ValueError:
                            pass
                    out.append(item)
            return {"markups": out, "count": len(out)}
        finally:
            doc.close()

    def takeoff_quantities(self, path=None):
        from . import annotate
        doc = self._open(path)
        try:
            groups, pending = {}, []
            for it in annotate.takeoff_items(doc):
                name = it.get("group") or it.get("label") or it["type"]
                row = {"subject": name, "kind": it["type"],
                       "unit": it.get("unit", "")}
                if it.get("pending"):
                    pending.append({**row, "quantity": round(it["value"], 4),
                                    "page": it["page"] + 1})
                    continue
                key = (name, it["type"], row["unit"])
                g = groups.setdefault(key, {**row, "quantity": 0.0,
                                            "measurements": 0,
                                            "pages": set()})
                g["quantity"] += it["value"]
                g["measurements"] += 1
                g["pages"].add(it["page"] + 1)
            rows = []
            for g in groups.values():
                g["quantity"] = round(g["quantity"], 4)
                g["pages"] = sorted(g["pages"])
                rows.append(g)
            rows.sort(key=lambda r: (r["subject"].lower(), r["kind"]))
            return {"quantities": rows, "awaiting_review": pending}
        finally:
            doc.close()

    def find_text(self, path=None, query="", page=None):
        from . import aichange
        doc = self._open(path)
        try:
            only = None if page is None else self._page(doc, page)
            try:
                return aichange.find_text(doc, query, only)
            except aichange.ChangeError as e:
                raise ToolError(str(e)) from None
        finally:
            doc.close()

    def page_lines(self, path=None, page=1):
        from . import aichange
        doc = self._open(path)
        try:
            pno = self._page(doc, page)
            pg = doc[pno]
            own = aichange.own_rect(pg)
            return {"page": page,
                    "size": [round(own.width), round(own.height)],
                    "scale": aichange.scale_words(doc, pno),
                    "lines": aichange.page_lines(pg, most=1500)}
        finally:
            doc.close()

    # -- changes (only with --allow-changes)
    def _open_to_change(self, path):
        """The document, and its real path, for a change. Refused when it
        is open in QuantiSheet or can't be written."""
        from . import jobsafe
        doc = self._open(path)
        p = doc.name
        try:
            who = jobsafe.who_has(p)
        except Exception:                                 # noqa: BLE001
            who = None
        if who is None:
            try:
                from . import aichange
                who = aichange.open_in_app(p) or None
            except Exception:                             # noqa: BLE001
                who = None
        if who is not None:
            doc.close()
            raise ToolError(
                "That PDF is open in QuantiSheet, so it wasn't changed "
                "(the open window would overwrite the change). The user "
                "can let AI apps work on the PDFs open there (Review > "
                "Connect AI Apps, \"Let AI apps work on the PDFs open "
                "here\"), type the request there - Review > Ask AI to "
                "Make Changes - or close the PDF and ask again.")
        if not os.access(p, os.W_OK):
            doc.close()
            raise ToolError("That PDF is read-only.")
        return doc, p

    @staticmethod
    def _write(doc, path):
        """Save the changed document over its file: added to the end when
        the PDF allows it (earlier signatures stay as they were), else
        rewritten through a temporary file beside it."""
        import fitz
        try:
            if doc.can_save_incrementally():
                doc.saveIncr()
                return
        except Exception:                                 # noqa: BLE001
            log.warning("incremental save failed", exc_info=True)
        tmp = path + ".qsai.tmp"
        try:
            doc.save(tmp, garbage=0, deflate=True,
                     encryption=fitz.PDF_ENCRYPT_KEEP)
            doc.close()
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass

    def make_changes(self, path=None, changes=(), request="", preview=False):
        from . import aichange
        doc, p = self._open_to_change(path)
        try:
            by = aichange.by_line(self.client)
            try:
                items = aichange.resolve(doc, changes, by)
            except aichange.ChangeError as e:
                raise ToolError(str(e)) from None
            cant = [{"change": it["n"], "why": it["error"]}
                    for it in items if not it["ok"]]
            ready = [it for it in items if it["ok"]]
            if preview or not ready:
                return {"changed": False, "preview": bool(preview),
                        "would_do": [it["text"] for it in ready],
                        "cant": cant}
            key = aichange.doc_key(doc, p)
            step = aichange.apply(doc, ready, request, by)
            if not step["changes"]:
                return {"changed": False, "cant": cant + [
                    {"change": t, "why": "QuantiSheet couldn't make it."}
                    for t in step.get("failed", [])]}
            try:
                self._write(doc, p)
            except Exception as e:                        # noqa: BLE001
                log.warning("AI change not saved", exc_info=True)
                raise ToolError("The change couldn't be saved to the file "
                                f"({e.__class__.__name__}). Nothing was "
                                "changed.") from None
            aichange.record_step(key, step, os.path.basename(p))
            out = {"changed": True, "change_id": step["id"],
                   "did": step["changes"], "figures": FIGURES, "cant": cant,
                   "undo": "undo_change takes this back; in QuantiSheet, "
                           "Review > AI Changes lists it."}
            if step.get("failed"):
                out["failed"] = step["failed"]
            if any(it.get("do") == "add_measurement" for it in ready):
                out["note"] = ("The measurements wait for the user to "
                               "accept them in QuantiSheet (Takeoff > "
                               "Check Takeoff) and are in no total until "
                               "then.")
            return out
        finally:
            if not doc.is_closed:
                doc.close()

    def list_changes(self, path=None):
        from . import aichange
        doc = self._open(path)
        try:
            steps = aichange.read_log(aichange.doc_key(doc, doc.name))
        finally:
            doc.close()
        return {"changes": [aichange.public_step(s)
                            for s in reversed(steps)]}

    def undo_change(self, path=None, change_id=None):
        from . import aichange
        doc, p = self._open_to_change(path)
        try:
            key = aichange.doc_key(doc, p)
            steps = [s for s in aichange.read_log(key) if not s.get("undone")]
            if change_id:
                steps = [s for s in steps if s.get("id") == change_id]
            if not steps:
                raise ToolError("There is no AI change to undo in that "
                                "PDF." if not change_id else
                                "No change with that id is waiting to be "
                                "undone (see list_changes).")
            step = steps[-1]
            res = aichange.undo(doc, step)
            if not (res["undone"] or res["partly"]):
                return {"undone": False, "notes": res["notes"] or [
                    "Nothing of that change is left in the file."]}
            try:
                self._write(doc, p)
            except Exception as e:                        # noqa: BLE001
                log.warning("undo not saved", exc_info=True)
                raise ToolError("The undo couldn't be saved to the file "
                                f"({e.__class__.__name__}).") from None
            aichange.mark_undone(key, step["id"], res["partly"])
            return {"undone": True, "partly": res["partly"],
                    "took_back": step.get("changes", []),
                    "notes": res["notes"]}
        finally:
            if not doc.is_closed:
                doc.close()

    def search_prices(self, query, limit=25):
        from . import pricedb
        words = [w for w in (query or "").lower().split() if w][:8]
        if not words:
            raise ToolError("Give words to search for.")
        where = " AND ".join("(lower(code) LIKE ? ESCAPE '\\' OR "
                             "lower(desc) LIKE ? ESCAPE '\\')"
                             for _ in words)
        args = []
        for w in words:
            w = w.replace("\\", "\\\\").replace("%", "\\%").replace(
                "_", "\\_")
            args += [f"%{w}%", f"%{w}%"]
        try:
            with pricedb.connect() as con:
                cols = {r[1] for r in con.execute("PRAGMA table_info(items)")}
                pick = [c for c in ("book", "code", "desc", "unit", "material",
                                    "labor", "equipment", "sub", "crew")
                        if c in cols]
                rows = con.execute(
                    f"SELECT {', '.join(pick)} FROM items WHERE {where} "
                    "ORDER BY book, code LIMIT ?", args + [int(limit)])
                items = [{k: r[i] for i, k in enumerate(pick)
                          if r[i] not in (None, "")} for r in rows]
        except Exception as e:                            # noqa: BLE001
            log.warning("price search failed", exc_info=True)
            raise ToolError(f"The price database can't be read "
                            f"({e.__class__.__name__}).") from None
        return {"query": query, "items": items}

    # -- protocol
    # -- the live link (app/ai_live.py): PDFs open in QuantiSheet
    def _live(self):
        """The running QuantiSheet's live link, or None. Asked once a
        call: QuantiSheet may have been opened or closed since."""
        try:
            from . import ai_live
            return ai_live.client()
        except Exception:                                 # noqa: BLE001
            log.debug("live link not reached", exc_info=True)
            return None

    def open_pdfs(self):
        live = self._live()
        if live is None:
            return {"connected": False, "open": [], "note": (
                "QuantiSheet isn't open, or it isn't letting AI apps work "
                "on its open PDFs (Review > Connect AI Apps). Give the "
                "full path of a PDF instead.")}
        return {"connected": True, "open": live.ask("open")}

    def _route(self, name, args):
        """Send a call for a PDF open in QuantiSheet there. Returns its
        result, or None to do it here from the file."""
        props = next(t for t in self.tools
                     if t["name"] == name)["inputSchema"]["properties"]
        if "path" not in props:
            return None
        live = self._live()
        path = args.get("path")
        if live is None:
            if path is None:
                raise ToolError(
                    "Give the full path of a PDF. (Leaving it out means "
                    "the PDF the user is looking at in QuantiSheet, and "
                    "QuantiSheet isn't open or isn't letting AI apps work "
                    "on its open PDFs: Review > Connect AI Apps.)")
            return None
        opened = live.ask("open")
        if path is None:
            if not any(o.get("looking_at") for o in opened):
                raise ToolError("No PDF is open in QuantiSheet. Ask the "
                                "user to open one, or give a full path.")
        else:
            want = os.path.normcase(os.path.realpath(
                os.path.expanduser(path.strip())))
            hit = [o for o in opened if o.get("path") and os.path.normcase(
                os.path.realpath(o["path"])) == want]
            if not hit:
                return None
            path = hit[0]["path"]
        return live.ask("call", timeout_ms=300000, path=path, name=name,
                        args={k: v for k, v in args.items() if k != "path"},
                        client=self.client,
                        allow_changes=self.allow_changes)

    def call_tool(self, name, args):
        fn = {t["name"]: getattr(self, t["name"])
              for t in self.tools}.get(name)
        if fn is None:
            raise ToolError(f"No tool named {name!r}.")
        if not isinstance(args, dict):
            raise ToolError("Arguments must be an object.")
        schema = next(t for t in self.tools
                      if t["name"] == name)["inputSchema"]
        allowed = set(schema["properties"])
        extra = set(args) - allowed
        if extra:
            raise ToolError("Unknown argument(s): " + ", ".join(sorted(extra)))
        missing = [k for k in schema["required"] if k not in args]
        if missing:
            raise ToolError("Missing: " + ", ".join(missing))
        for k, v in args.items():
            want = schema["properties"][k]["type"]
            if want == "integer" and (not isinstance(v, int) or
                                      isinstance(v, bool)):
                raise ToolError(f"{k} must be a whole number.")
            if want == "string" and not isinstance(v, str):
                raise ToolError(f"{k} must be text.")
            if want == "array" and not isinstance(v, list):
                raise ToolError(f"{k} must be a list.")
            if want == "boolean" and not isinstance(v, bool):
                raise ToolError(f"{k} must be true or false.")
            lo = schema["properties"][k].get("minimum")
            hi = schema["properties"][k].get("maximum")
            if want == "integer" and ((lo is not None and v < lo) or
                                      (hi is not None and v > hi)):
                raise ToolError(f"{k} is out of range.")
        if "path" in args and not args["path"].strip():
            raise ToolError("Give the full path of a PDF file.")
        done = self._route(name, args)
        if done is not None:
            return done
        return fn(**args)

    def handle(self, msg):
        """The reply to one JSON-RPC message, or None for a notification."""
        if not isinstance(msg, dict) or msg.get("jsonrpc") != "2.0":
            return _error(None, -32600, "Invalid Request")
        mid = msg.get("id")
        method = msg.get("method")
        params = msg.get("params") or {}
        if "id" not in msg:                  # a notification: no reply
            return None
        if method == "initialize":
            asked = params.get("protocolVersion")
            ver = asked if asked in PROTOCOL_VERSIONS else \
                PROTOCOL_VERSIONS[0]
            info = params.get("clientInfo") if isinstance(params, dict) \
                else None
            if isinstance(info, dict):
                name = info.get("title") or info.get("name")
                if isinstance(name, str):
                    self.client = _client_name(name)
            return _result(mid, {
                "protocolVersion": ver,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "title": "QuantiSheet",
                               "version": __version__},
                "instructions": (
                    "QuantiSheet reads construction PDFs on this computer: "
                    "drawings, specs, markups and takeoff quantities, and "
                    "searches its price database. Paths are full file "
                    "paths; pages count from 1. open_pdfs lists the PDFs "
                    "open in QuantiSheet; leave path out to work on the "
                    "one the user is looking at. " + (
                        "It can also change a PDF with make_changes: only "
                        "when the user asks for a change, and tell them "
                        "what was changed. Every change is logged and "
                        "undo_change takes it back."
                        if self.allow_changes else "Nothing is changed."))})
        if method == "ping":
            return _result(mid, {})
        if method == "tools/list":
            return _result(mid, {"tools": self.tools})
        if method == "tools/call":
            if not isinstance(params, dict):
                return _error(mid, -32602, "Invalid params")
            try:
                out = self.call_tool(params.get("name"),
                                     params.get("arguments") or {})
            except ToolError as e:
                return _result(mid, {"content": [{"type": "text",
                                                  "text": str(e)}],
                                     "isError": True})
            except Exception as e:                        # noqa: BLE001
                log.warning("tool %s failed", params.get("name"),
                            exc_info=True)
                return _result(mid, {"content": [{
                    "type": "text", "text": "QuantiSheet couldn't do that "
                    f"({e.__class__.__name__})."}], "isError": True})
            return _result(mid, {
                "content": [{"type": "text",
                             "text": json.dumps(out, ensure_ascii=False)}],
                "structuredContent": out, "isError": False})
        return _error(mid, -32601, f"Method not found: {method}")


def _client_name(name):
    """The assistant's name for the author line of what it changes, as
    the assistant gives it, without a trailing "-ai", "Desktop" or "App":
    "acme-ai" and "Acme Desktop" read "Acme"."""
    n = " ".join(str(name).split())[:40]
    while True:
        m = re.sub(r"[-_ ]+(ai|desktop|app)$", "", n, flags=re.I)
        if m == n or not m:
            break
        n = m
    return n[:1].upper() + n[1:] if n.islower() else n


def _result(mid, result):
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def _error(mid, code, message):
    return {"jsonrpc": "2.0", "id": mid,
            "error": {"code": code, "message": message}}


def serve(stdin, stdout, server):
    """Read requests line by line until the assistant closes the pipe."""
    while True:
        line = stdin.readline(MAX_LINE + 1)
        if not line:
            return 0
        if len(line) > MAX_LINE:
            # the rest of an over-long line is skipped
            while line and not line.endswith(b"\n"):
                line = stdin.readline(MAX_LINE + 1)
            reply = _error(None, -32600, "Request too large")
        elif not line.strip():
            continue
        else:
            try:
                msg = json.loads(line)
            except ValueError:
                reply = _error(None, -32700, "Parse error")
            else:
                if isinstance(msg, list):     # batches aren't part of MCP
                    reply = _error(None, -32600, "Batches aren't supported")
                else:
                    reply = server.handle(msg)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False)
                         .encode("utf-8") + b"\n")
            stdout.flush()


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(
        prog="quantisheet mcp",
        description="Let an AI assistant (MCP client) read PDFs, markups, "
                    "takeoff quantities and prices through QuantiSheet, "
                    "and - with --allow-changes - change them.")
    ap.add_argument("--folder", action="append", default=[],
                    help="only PDFs under this folder (repeat for more)")
    ap.add_argument("--allow-changes", action="store_true",
                    help="let the assistant change PDFs too: add markups "
                         "and measurements, edit or delete markups, name "
                         "sheets, set scales. Every change is logged and "
                         "can be undone (Review > AI Changes)")
    a = ap.parse_args(list(argv or []))
    # stdout carries the protocol: every log line goes to stderr
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    from . import policy
    try:
        policy.check("ai")
    except policy.Blocked as e:
        print(f"QuantiSheet MCP server: {e}", file=sys.stderr)
        return 3
    for f in a.folder:
        if not os.path.isdir(f):
            print(f"QuantiSheet MCP server: no such folder: {f}",
                  file=sys.stderr)
            return 2
    try:
        import fitz
        fitz.TOOLS.mupdf_display_errors(False)   # MuPDF prints to stdout
        fitz.TOOLS.mupdf_display_warnings(False)
    except Exception:                                     # noqa: BLE001
        pass
    import io
    from .browserhost import _std_streams
    try:
        stdin, stdout = _std_streams()
    except OSError:
        print("QuantiSheet MCP server: start it from an AI assistant "
              "(it talks over standard input and output).", file=sys.stderr)
        return 2
    if isinstance(stdin, io.RawIOBase):
        stdin = io.BufferedReader(stdin)
    # nothing else may write to the protocol's stream
    sys.stdout = sys.stderr
    return serve(stdin, stdout, Server(a.folder, a.allow_changes))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
