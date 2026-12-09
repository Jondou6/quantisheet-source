"""QuantiSheet as an MCP server (plan item 7): Claude and other AI
assistants that speak the Model Context Protocol can read drawings,
markups, takeoff quantities and the price database through QuantiSheet.

Start it from the assistant's settings with the command

    QuantiSheet.exe mcp [--folder C:\\Jobs] [--folder D:\\Bids]

(or `python quantisheet.py mcp ...` from source). It talks JSON-RPC over
its standard input and output, one message per line, the way MCP's stdio
transport does - there is no network port, so nothing outside the PC can
reach it, and the assistant reaches only what it asks for here.

What it can do (all read-only in this first version: it never changes a
file):
  pdf_info              pages, sheet sizes, title, markup and takeoff counts
  search_text           find words in a PDF, with the page and a snippet
  page_text             the text of one page
  list_markups          every markup: kind, subject, comment, author,
                        status, page
  takeoff_quantities    measured quantities grouped the way the Takeoff
                        panel groups them (subject, kind, unit), with totals
  search_prices         items in the price database (cost books)

--folder limits it to PDFs under those folders (any number). Without one
it reads any PDF path the assistant names, as the person running it
could. The IT department's DisableAI policy turns it off.
"""
import json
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


class ToolError(ValueError):
    """A problem the assistant should be told about (isError result)."""


# ---- the tools ---------------------------------------------------------------

def _schema(props, required=()):
    return {"type": "object", "properties": props,
            "required": list(required), "additionalProperties": False}


PATH = {"type": "string",
        "description": "Full path of a PDF file on this computer."}

TOOLS = [
    {"name": "pdf_info",
     "description": "Pages, sheet sizes, title, and how many markups and "
                    "takeoff measurements a PDF has.",
     "inputSchema": _schema({"path": PATH}, ["path"])},
    {"name": "search_text",
     "description": "Find a word or phrase in a PDF (case does not "
                    "matter). Returns page numbers (from 1) and a "
                    "snippet of the text around each hit.",
     "inputSchema": _schema({
         "path": PATH,
         "query": {"type": "string", "minLength": 1},
         "max_results": {"type": "integer", "minimum": 1,
                         "maximum": 500, "default": 50}},
         ["path", "query"])},
    {"name": "page_text",
     "description": "The text of one page of a PDF (pages count from 1). "
                    "Long pages are cut at 20,000 characters.",
     "inputSchema": _schema({"path": PATH,
                             "page": {"type": "integer", "minimum": 1}},
                            ["path", "page"])},
    {"name": "list_markups",
     "description": "Every markup in a PDF: page, kind, subject, comment, "
                    "author and review status. Optionally one page.",
     "inputSchema": _schema({"path": PATH,
                             "page": {"type": "integer", "minimum": 1}},
                            ["path"])},
    {"name": "takeoff_quantities",
     "description": "The takeoff measurements in a PDF made with "
                    "QuantiSheet, grouped by subject, kind and unit, with "
                    "totals. Measurements still waiting for review are "
                    "listed apart and left out of the totals.",
     "inputSchema": _schema({"path": PATH}, ["path"])},
    {"name": "search_prices",
     "description": "Search the price database (cost books) by words in "
                    "the code or description. Returns unit, material, "
                    "labor, equipment and subcontract prices.",
     "inputSchema": _schema({
         "query": {"type": "string", "minLength": 1},
         "limit": {"type": "integer", "minimum": 1, "maximum": 200,
                   "default": 25}}, ["query"])},
]


class Server:
    def __init__(self, folders=()):
        self.folders = [os.path.normcase(os.path.realpath(f))
                        for f in folders]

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
    def pdf_info(self, path):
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

    def search_text(self, path, query, max_results=50):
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

    def page_text(self, path, page):
        doc = self._open(path)
        try:
            pno = self._page(doc, page)
            text = doc.load_page(pno).get_text()
            return {"page": page, "text": text[:MAX_TEXT],
                    "cut": len(text) > MAX_TEXT}
        finally:
            doc.close()

    def list_markups(self, path, page=None):
        from . import annotate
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
                    item = {"page": pno + 1, "kind": a.type[1],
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

    def takeoff_quantities(self, path):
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
    def call_tool(self, name, args):
        fn = {t["name"]: getattr(self, t["name"]) for t in TOOLS}.get(name)
        if fn is None:
            raise ToolError(f"No tool named {name!r}.")
        if not isinstance(args, dict):
            raise ToolError("Arguments must be an object.")
        schema = next(t for t in TOOLS if t["name"] == name)["inputSchema"]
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
            lo = schema["properties"][k].get("minimum")
            hi = schema["properties"][k].get("maximum")
            if want == "integer" and ((lo is not None and v < lo) or
                                      (hi is not None and v > hi)):
                raise ToolError(f"{k} is out of range.")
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
            return _result(mid, {
                "protocolVersion": ver,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "title": "QuantiSheet",
                               "version": __version__},
                "instructions": (
                    "QuantiSheet reads construction PDFs on this computer: "
                    "drawings, specs, markups and takeoff quantities, and "
                    "searches its price database. Paths are full file "
                    "paths; pages count from 1. Nothing is changed.")})
        if method == "ping":
            return _result(mid, {})
        if method == "tools/list":
            return _result(mid, {"tools": TOOLS})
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
                    "takeoff quantities and prices through QuantiSheet.")
    ap.add_argument("--folder", action="append", default=[],
                    help="only PDFs under this folder (repeat for more)")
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
    return serve(stdin, stdout, Server(a.folder))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
