"""QuantiSheet's MCP server (plan item 7, Dec 6): an AI assistant reads
drawings, markups, takeoff quantities and prices over stdin/stdout."""
import io
import json
import os
import subprocess
import sys

import pytest

fitz = pytest.importorskip("fitz")

from app import annotate, mcp_server  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _job(path):
    d = fitz.open()
    p1 = d.new_page(width=1224, height=792)
    p1.insert_text((72, 72), "A-101 FLOOR PLAN  Type X gypsum board")
    p2 = d.new_page(width=1224, height=792)
    p2.insert_text((72, 72), "Specification 09 29 00 Gypsum Board")
    a = d[0].add_rect_annot(fitz.Rect(300, 300, 400, 400))
    a.set_info(subject="Cloud+", content="Check ceiling height",
               title="Roger")
    a.update()
    for v in (120.0, 80.5):
        annotate.apply_op(d, annotate.new_op(
            "add_polygon", 0, pts=[[100, 600], [200, 600], [200, 700]],
            label=f"Carpet: {v} sq ft",
            measure={"type": "area", "value": v, "unit": "sq ft",
                     "group": "Carpet"}))
    annotate.apply_op(d, annotate.new_op(
        "add_polyline", 1, pts=[[100, 500], [400, 500]],
        label="Wall A: 30 ft",
        measure={"type": "length", "value": 30.0, "unit": "ft",
                 "group": "Wall A"}))
    d.save(path)
    d.close()
    return path


@pytest.fixture
def job(tmp_path):
    return _job(str(tmp_path / "job.pdf"))


def _call(server, name, args, mid=1):
    reply = server.handle({"jsonrpc": "2.0", "id": mid, "method":
                           "tools/call", "params": {"name": name,
                                                    "arguments": args}})
    assert reply["id"] == mid
    return reply["result"]


def test_handshake_and_tool_list():
    s = mcp_server.Server()
    r = s.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                  "params": {"protocolVersion": "2025-06-18",
                             "capabilities": {}, "clientInfo": {
                                 "name": "test", "version": "1"}}})
    assert r["result"]["protocolVersion"] == "2025-06-18"
    assert r["result"]["serverInfo"]["name"] == "quantisheet"
    assert "tools" in r["result"]["capabilities"]
    # an unknown protocol version gets the newest this server speaks
    r = s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                  "params": {"protocolVersion": "1999-01-01"}})
    assert r["result"]["protocolVersion"] == mcp_server.PROTOCOL_VERSIONS[0]
    assert s.handle({"jsonrpc": "2.0",
                     "method": "notifications/initialized"}) is None
    names = [t["name"] for t in s.handle(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        ["result"]["tools"]]
    # read-only unless started with --allow-changes (tests/test_aichange.py)
    assert names == ["open_pdfs", "pdf_info", "search_text", "page_text",
                     "list_markups",
                     "takeoff_quantities", "find_text", "page_lines",
                     "search_prices"]
    assert s.handle({"jsonrpc": "2.0", "id": 3, "method": "ping"}) == \
        {"jsonrpc": "2.0", "id": 3, "result": {}}
    assert s.handle({"jsonrpc": "2.0", "id": 4, "method": "nope"})[
        "error"]["code"] == -32601


def test_reads_a_drawing(job):
    s = mcp_server.Server()
    info = _call(s, "pdf_info", {"path": job})["structuredContent"]
    assert info["pages"] == 2 and info["takeoff_measurements"] == 3
    assert info["page_sizes"] == {"17.0 x 11.0 in": 2}
    hits = _call(s, "search_text", {"path": job, "query": "gypsum board"})
    hits = hits["structuredContent"]["hits"]
    assert [h["page"] for h in hits] == [1, 2]
    assert "Type X gypsum board" in hits[0]["snippet"]
    text = _call(s, "page_text", {"path": job, "page": 2})
    assert "09 29 00" in text["structuredContent"]["text"]
    marks = _call(s, "list_markups", {"path": job})["structuredContent"]
    cloud = [m for m in marks["markups"] if m["subject"] == "Cloud+"]
    assert cloud and cloud[0]["comment"] == "Check ceiling height"
    assert cloud[0]["author"] == "Roger" and cloud[0]["page"] == 1
    carpet = [m for m in marks["markups"] if m.get("takeoff")
              and m["subject"] == "Carpet"]
    assert sorted(m["takeoff"]["quantity"] for m in carpet) == [80.5, 120.0]
    only2 = _call(s, "list_markups", {"path": job, "page": 2})
    assert {m["page"] for m in only2["structuredContent"]["markups"]} == {2}


def test_takeoff_quantities_grouped(job):
    out = _call(mcp_server.Server(), "takeoff_quantities", {"path": job})
    rows = out["structuredContent"]["quantities"]
    assert rows == [
        {"subject": "Carpet", "kind": "area", "unit": "sq ft",
         "quantity": 200.5, "measurements": 2, "pages": [1]},
        {"subject": "Wall A", "kind": "length", "unit": "ft",
         "quantity": 30.0, "measurements": 1, "pages": [2]}]
    # the same thing as text for clients that read only text
    assert json.loads(out["content"][0]["text"]) == out["structuredContent"]


def test_bad_requests_are_told_not_crashed(job, tmp_path):
    s = mcp_server.Server()
    r = _call(s, "page_text", {"path": job, "page": 9})
    assert r["isError"] and "1 to 2" in r["content"][0]["text"]
    assert _call(s, "pdf_info", {"path": str(tmp_path / "x.pdf")})["isError"]
    assert _call(s, "pdf_info", {"path": __file__})["isError"]   # not a PDF
    assert _call(s, "pdf_info", {"path": job, "extra": 1})["isError"]
    assert _call(s, "page_text", {"path": job, "page": "2"})["isError"]
    assert _call(s, "search_text", {"path": job})["isError"]
    assert _call(s, "rm_rf", {})["isError"]
    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"not a pdf at all")
    assert _call(s, "pdf_info", {"path": str(fake)})["isError"]


def test_folder_limit(job, tmp_path):
    inside = mcp_server.Server([str(tmp_path)])
    assert not _call(inside, "pdf_info", {"path": job})["isError"]
    other = tmp_path.parent / (tmp_path.name + "_other")
    other.mkdir()
    outside = mcp_server.Server([str(other)])
    r = _call(outside, "pdf_info", {"path": job})
    assert r["isError"] and "outside the folders" in r["content"][0]["text"]
    # a path that climbs out with .. is still outside
    sneaky = os.path.join(str(other), "..", tmp_path.name, "job.pdf")
    assert _call(outside, "pdf_info", {"path": sneaky})["isError"]


def test_price_search(monkeypatch):
    import sqlite3
    from contextlib import contextmanager
    con = sqlite3.connect(":memory:")
    con.execute("CREATE TABLE items (book, code, desc, unit, material, "
                "labor, equipment, sub, crew)")
    con.executemany("INSERT INTO items VALUES (?,?,?,?,?,?,?,?,?)", [
        ("Sample", "09 29 00.10", "Gypsum board 5/8 type X", "SF", 0.62,
         0.85, None, None, "Drywall"),
        ("Sample", "09 68 13", "Carpet tile", "SY", 28.0, 6.5, None, None,
         ""),
        ("Sample", "50_PCT", "100% off_promo", "EA", 1, 1, None, None, "")])

    @contextmanager
    def fake():
        yield con
    from app import pricedb
    monkeypatch.setattr(pricedb, "connect", lambda write=False: fake())
    s = mcp_server.Server()
    got = _call(s, "search_prices", {"query": "gypsum type x"})
    items = got["structuredContent"]["items"]
    assert [i["code"] for i in items] == ["09 29 00.10"]
    assert items[0]["material"] == 0.62 and "equipment" not in items[0]
    # % and _ are searched as themselves
    assert [i["code"] for i in _call(s, "search_prices", {"query": "_"})[
        "structuredContent"]["items"]] == ["50_PCT"]
    assert _call(s, "search_prices", {"query": "carpet", "limit": 0})[
        "isError"]


def test_serve_over_pipes(job):
    lines = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {
            "name": "pdf_info", "arguments": {"path": job}}}]
    raw = b"".join(json.dumps(x).encode() + b"\n" for x in lines)
    raw += b"{not json\n\n[1,2]\n"
    out = io.BytesIO()
    assert mcp_server.serve(io.BytesIO(raw), out, mcp_server.Server()) == 0
    replies = [json.loads(x) for x in out.getvalue().splitlines()]
    assert [r.get("id") for r in replies] == [1, 2, None, None]
    assert replies[1]["result"]["structuredContent"]["pages"] == 2
    assert replies[2]["error"]["code"] == -32700
    assert replies[3]["error"]["code"] == -32600


def test_runs_as_a_program(job):
    """`quantisheet.py mcp` speaks only protocol on stdout."""
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18"}},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
             "params": {"name": "takeoff_quantities",
                        "arguments": {"path": job}}}]
    p = subprocess.run(
        [sys.executable, os.path.join(ROOT, "quantisheet.py"), "mcp",
         "--folder", os.path.dirname(job)],
        input=b"".join(json.dumps(m).encode() + b"\n" for m in msgs),
        capture_output=True, timeout=120, cwd=ROOT)
    assert p.returncode == 0, p.stderr.decode()[-2000:]
    replies = [json.loads(x) for x in p.stdout.splitlines()]
    assert [r["id"] for r in replies] == [1, 2]
    rows = replies[1]["result"]["structuredContent"]["quantities"]
    assert {r["subject"] for r in rows} == {"Carpet", "Wall A"}


def test_turned_off_by_it_policy(monkeypatch):
    from app import policy
    monkeypatch.setattr(policy, "allowed", lambda cat: cat != "ai")
    assert mcp_server.main([]) == 3
