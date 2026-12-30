"""Review > Connect AI Apps and the live link (Dec 29, 2026: the AI
takeoff videos' gap 7). app/ai_connect.py writes QuantiSheet's AI
connection into the AI apps' settings files and tests it; app/ai_live.py
lets the AI connection read and mark the PDFs open in the window. No AI
is called here: the "app" is this test, speaking the same protocol."""
import json
import os
import queue
import subprocess
import sys
import threading
import time

import pytest

fitz = pytest.importorskip("fitz")

from app import ai_connect, extnames  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def homes(tmp_path, monkeypatch):
    """Both apps' settings folders under tmp_path."""
    cfg = tmp_path / "appdata"
    monkeypatch.setenv("APPDATA", str(cfg))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(cfg))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.setenv(extnames.PRESET_B_APP_HOME_ENV,
                       str(tmp_path / "pb"))
    if sys.platform == "darwin":
        monkeypatch.setattr(ai_connect, "_app_data", lambda: str(cfg))
    return tmp_path


def _cloud_path(homes):
    return ai_connect.config_paths("cloudai")[0]


def test_command_is_this_quantisheet():
    prog, pre = ai_connect.command()
    assert prog == sys.executable
    assert pre == [os.path.join(ROOT, "quantisheet.py")]
    ent = ai_connect.entry(["/jobs/a"], True)
    assert ent["args"][-4:] == ["mcp", "--allow-changes", "--folder",
                                os.path.abspath("/jobs/a")]
    assert ai_connect.parse_args(ent["args"]) == (
        [os.path.abspath("/jobs/a")], True)
    assert ai_connect.entry()["args"][-1] == "mcp"


def test_cloud_app_json_keeps_the_rest_and_backs_up(homes):
    path = _cloud_path(homes)
    assert not ai_connect.installed("cloudai")
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"theme": "dark", "mcpServers": {
            "other": {"command": "x", "args": []}}}, f)
    assert ai_connect.installed("cloudai")
    assert ai_connect.status("cloudai")["connected"] is False
    assert ai_connect.connect("cloudai", [], True) == [path]
    data = json.load(open(path, encoding="utf-8"))
    assert data["theme"] == "dark" and "other" in data["mcpServers"]
    assert data["mcpServers"]["quantisheet"] == ai_connect.entry([], True)
    assert os.path.isfile(path + ai_connect.BACKUP)
    st = ai_connect.status("cloudai")
    assert st["connected"] and st["allow_changes"] and not st["stale"]
    # another QuantiSheet (moved, older): Connect should be clicked again
    data["mcpServers"]["quantisheet"]["command"] = "/old/QuantiSheet"
    json.dump(data, open(path, "w", encoding="utf-8"))
    assert ai_connect.status("cloudai")["stale"]
    assert ai_connect.disconnect("cloudai") == [path]
    data = json.load(open(path, encoding="utf-8"))
    assert "quantisheet" not in data["mcpServers"] and \
        "other" in data["mcpServers"]


def test_cloud_app_bad_file_is_left_alone(homes):
    path = _cloud_path(homes)
    os.makedirs(os.path.dirname(path))
    open(path, "w").write("{ not json")
    with pytest.raises(ai_connect.ConnectError, match="left alone"):
        ai_connect.connect("cloudai")
    assert open(path).read() == "{ not json"
    assert "left alone" in ai_connect.status("cloudai")["error"]


def test_cloud_app_store_copy_is_written_too(homes, monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    pk = (homes / "local" / "Packages" /
          extnames.CLOUD_AI_APP_PACKAGES.replace("*", "abc123") / "LocalCache" /
          "Roaming" / extnames.CLOUD_AI_APP_DIR)
    pk.mkdir(parents=True)
    files = ai_connect.connect("cloudai")
    assert files == [str(pk / extnames.CLOUD_AI_APP_CONFIG)]
    (homes / "appdata" / extnames.CLOUD_AI_APP_DIR).mkdir(parents=True)
    assert len(ai_connect.connect("cloudai")) == 2


TOML = """model = "x"

[mcp_servers.other]
command = "y"
args = ["--z"]

[mcp_servers.quantisheet]
command = "old"
args = []

[mcp_servers.quantisheet.env]
A = "1"

[profiles.fast]
model = "z"
"""


def test_preset_b_toml_replaces_only_its_own_table(homes):
    tomllib = pytest.importorskip("tomllib")
    path = ai_connect.config_paths("presetb")[0]
    os.makedirs(os.path.dirname(path))
    open(path, "w", encoding="utf-8").write(TOML)
    assert ai_connect.status("presetb")["stale"]      # "old" command
    odd = homes / 'Jobs "x"'
    odd.mkdir()
    ai_connect.connect("presetb", [str(odd)], False)
    data = tomllib.loads(open(path, encoding="utf-8").read())
    assert data["model"] == "x" and data["profiles"]["fast"]["model"] == "z"
    assert data["mcp_servers"]["other"]["command"] == "y"
    q = data["mcp_servers"]["quantisheet"]
    assert "env" not in q
    assert q["command"] == sys.executable
    assert q["args"][-3:] == ["mcp", "--folder", str(odd)]
    assert q["startup_timeout_sec"] >= 30
    assert ai_connect.status("presetb")["connected"] and \
        not ai_connect.status("presetb")["stale"]
    ai_connect.connect("presetb", [], True)           # again: one table
    text = open(path, encoding="utf-8").read()
    assert text.count("[mcp_servers.quantisheet]") == 1
    assert ai_connect.disconnect("presetb") == [path]
    data = tomllib.loads(open(path, encoding="utf-8").read())
    assert set(data["mcp_servers"]) == {"other"}
    assert open(path + ai_connect.BACKUP, encoding="utf-8").read() == TOML


def test_a_folder_that_is_not_there_is_refused(homes):
    with pytest.raises(ai_connect.ConnectError, match="no folder"):
        ai_connect.connect("cloudai", [str(homes / "nope")])
    assert not os.path.exists(ai_connect.config_paths("cloudai")[0])


def test_preset_b_new_file(homes):
    tomllib = pytest.importorskip("tomllib")
    files = ai_connect.connect("presetb")
    data = tomllib.loads(open(files[0], encoding="utf-8").read())
    assert data["mcp_servers"]["quantisheet"]["args"][-1] == "mcp"


def test_setup_text_has_both_layouts():
    text = ai_connect.setup_text(["/j"], True)
    assert '"mcpServers"' in text and "[mcp_servers.quantisheet]" in text
    assert "--allow-changes" in text


def test_test_connection_runs_the_real_server(homes, monkeypatch):
    monkeypatch.setenv("HOME", str(homes / "home"))     # no live link
    monkeypatch.setenv("USERPROFILE", str(homes / "home"))
    rep = ai_connect.test([], True)
    assert rep["ok"], rep
    assert "make_changes" in rep["tools"] and "open_pdfs" in rep["tools"]
    assert any("Live link: not reached" in ln for ln in rep["lines"])
    bad = ai_connect.test(ent={"command": str(homes / "nope"),
                               "args": ["mcp"]})
    assert not bad["ok"] and "couldn't be started" in bad["lines"][0]


# ---- the live link ---------------------------------------------------------------

def _job(path):
    d = fitz.open()
    for i in range(2):
        p = d.new_page(width=792, height=612)
        p.insert_text((100, 300), "VERIFY IN FIELD", fontsize=10)
        p.insert_text((560, 580), 'SCALE: 1/4" = 1\'-0"', fontsize=8)
    d.save(str(path))
    d.close()
    return str(path)


@pytest.fixture
def win(tmp_path, monkeypatch):
    pytest.importorskip("PySide6")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QMessageBox
    qapp = QApplication.instance() or QApplication([])
    from app import settings
    home = tmp_path / "home"
    monkeypatch.setattr(settings, "DIR", str(home / settings.DIR_NAME))
    monkeypatch.setattr(settings, "PATH",
                        str(home / settings.DIR_NAME / "settings.json"))
    monkeypatch.setattr(settings, "_cache", None)
    monkeypatch.setenv("QUANTISHEET_PIPE", f"qs-test-{os.getpid()}")
    for name in ("information", "warning"):
        monkeypatch.setattr(QMessageBox, name,
                            staticmethod(lambda *a, **k: 0))
    from app.main_window import MainWindow
    w = MainWindow()
    w.resize(1200, 900)
    yield w
    w._ai_live.stop()
    for v in w._all_views():
        v.dirty = False
    w.close()
    w.deleteLater()
    qapp.processEvents()


class App:
    """A pretend AI app: starts `quantisheet mcp` with its own home folder
    (the same per-user folder as the window) and talks to it while the
    window keeps running."""

    def __init__(self, home, flags=()):
        from PySide6.QtWidgets import QApplication
        self.qapp = QApplication.instance()
        env = dict(os.environ, HOME=str(home), USERPROFILE=str(home))
        self.p = subprocess.Popen(
            [sys.executable, os.path.join(ROOT, "quantisheet.py"), "mcp",
             *flags], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, cwd=ROOT, env=env)
        self.q = queue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        self.n = 0
        self.call_raw("initialize", {"protocolVersion": "2025-06-18",
                                     "clientInfo": {"name": "Tester"}})

    def _read(self):
        for line in self.p.stdout:
            self.q.put(json.loads(line))

    def call_raw(self, method, params):
        self.n += 1
        self.p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n,
                                       "method": method,
                                       "params": params}).encode() + b"\n")
        self.p.stdin.flush()
        end = time.monotonic() + 60
        while time.monotonic() < end:
            self.qapp.processEvents()                 # the window answers
            try:
                msg = self.q.get(timeout=0.02)
            except queue.Empty:
                continue
            if msg.get("id") == self.n:
                return msg
        raise AssertionError(self.p.stderr.read1(4000) if hasattr(
            self.p.stderr, "read1") else "no answer")

    def tool(self, name, **args):
        r = self.call_raw("tools/call", {"name": name, "arguments": args})
        res = r["result"]
        if res["isError"]:
            return res["content"][0]["text"]
        return res["structuredContent"]

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)


def test_live_link_reads_and_marks_the_open_pdf(win, tmp_path):
    from app import ai_live, aichange as ac, settings
    w = win
    path = _job(tmp_path / "plan.pdf")
    w.open_path(path)
    v = w._view
    assert w.command("Connect AI Apps…") is not None
    home = tmp_path / "home"

    (tmp_path / "x").mkdir()
    app = App(home, ["--allow-changes", "--folder", str(tmp_path / "x")])
    try:
        off = app.tool("open_pdfs")
        assert off["connected"] is False
        # without the live link the file on disk is all there is, and
        # it is outside --folder
        assert "outside the folders" in app.tool(
            "make_changes", path=path, changes=[{"do": "add_note",
                                                 "page": 1, "text": "x",
                                                 "at": [10, 10]}])

        dlg = w.ai_apps(show=False, tester=lambda *a: {
            "ok": True, "lines": ["fine"]})
        dlg.live.setChecked(True)                      # the tick box
        assert settings.get(ai_live.SETTING) is True
        assert w._ai_live.running()
        tk = os.listdir(os.path.join(settings.DIR, ai_live.TICKETS))
        assert tk == [f"{os.getpid()}.json"]
        if os.name != "nt":
            mode = os.stat(os.path.join(settings.DIR, ai_live.TICKETS,
                                        tk[0])).st_mode & 0o777
            assert mode == 0o600

        on = app.tool("open_pdfs")
        assert on["connected"] and len(on["open"]) == 1
        o = on["open"][0]
        assert o["looking_at"] and o["pages"] == 2 and o["page"] == 1
        # no path: the PDF in front; outside --folder but open: allowed
        assert app.tool("pdf_info")["pages"] == 2
        hits = app.tool("search_text", query="verify in field")
        assert len(hits["hits"]) == 2

        # an unsaved markup is seen: the live document, not the file
        res = app.tool("make_changes", request="cloud the verify notes",
                       changes=[{"do": "add_shape", "page": 1,
                                 "shape": "cloud",
                                 "around_text": "VERIFY IN FIELD",
                                 "comment": "RFI"}])
        assert res["changed"] and res["live"] and not res["saved"], res
        assert "QuantiSheet's own" in res["figures"]
        assert res["did"][0] in w.statusBar().currentMessage()
        assert v.dirty
        assert [m["author"] for m in ac.markups(v.doc)] == ["AI (Tester)"]
        assert app.tool("list_markups", path=path)["count"] == 1
        assert len(ac.markups(fitz.open(path))) == 0     # not saved yet
        assert v.history.undo_label().startswith("AI Changes")

        # a measurement waits for the person, as everywhere else
        res = app.tool("make_changes", changes=[{
            "do": "add_measurement", "page": 1, "type": "count",
            "points": [[100, 100], [300, 100]], "subject": "Door"}])
        assert res["changed"] and "wait" in res["note"]
        q = app.tool("takeoff_quantities")
        assert q["quantities"] == [] and len(q["awaiting_review"]) == 2

        log = app.tool("list_changes")["changes"]
        assert len(log) == 2
        undone = app.tool("undo_change")
        assert undone["undone"] and undone["live"]
        q = app.tool("takeoff_quantities")
        assert q["awaiting_review"] == []
        assert len(w.ai_changes(show=False).steps) == 2   # AI Changes

        # the tick box off: the link closes
        dlg.live.setChecked(False)
        assert not w._ai_live.running()
        assert app.tool("open_pdfs")["connected"] is False
    finally:
        app.close()


def test_live_link_refuses_a_wrong_ticket(win, tmp_path):
    from app import ai_live
    w = win
    w.open_path(_job(tmp_path / "p.pdf"))
    assert ai_live.handle(w, {"token": "nope", "op": "open"}, "right") == \
        {"ok": False, "error": "not allowed"}
    ok = ai_live.handle(w, {"token": "right", "op": "open"}, "right")
    assert ok["ok"] and ok["result"][0]["name"] == "p.pdf"
    # a change needs --allow-changes on the AI connection's side too
    r = ai_live.handle(w, {"token": "right", "op": "call", "path": None,
                           "name": "make_changes",
                           "args": {"changes": [{"do": "add_note"}]},
                           "allow_changes": False}, "right")
    assert not r["ok"] and "No tool named" in r["error"]


def test_dialog_connects_and_copies(win, homes, monkeypatch):
    from PySide6.QtWidgets import QApplication
    seen = []
    dlg = win.ai_apps(show=False, tester=lambda f, c: seen.append((f, c))
                      or {"ok": True, "lines": ["works"]})
    (homes / "jobs").mkdir()
    dlg.folders.setText(str(homes / "jobs"))
    dlg.changes.setChecked(False)
    files = dlg.connect_app("cloudai")
    assert files and os.path.isfile(files[0])
    # the test runs beside the window; wait for it
    end = time.monotonic() + 10
    while dlg._job is not None and time.monotonic() < end:
        QApplication.processEvents()
        time.sleep(0.02)
    assert seen == [([str(homes / "jobs")], False)]
    assert "Restart the app" in dlg.out.toPlainText()
    assert "Test passed" in dlg.out.toPlainText()
    state = dlg.rows["cloudai"][0].text()
    assert state.startswith("Connected, read only")
    dlg.changes.setChecked(True)
    dlg.refresh()
    assert dlg.rows["cloudai"][1].text() == "Update"
    text = dlg.copy_setup()
    assert QApplication.clipboard().text() == text
    assert dlg.disconnect_app("cloudai") == files
    assert not ai_connect.status("cloudai")["connected"]


# ---- the web version: Use With an AI App ----------------------------------------

def test_web_package_check_make_undo(tmp_path, monkeypatch):
    from app import aichange as ac, settings, webapi
    monkeypatch.setattr(settings, "DIR", str(tmp_path / "cfg"))
    for n in ("aiapp_package", "aiapp_check", "aiapp_apply", "aiapp_undo"):
        assert webapi.CALLS[n] is getattr(webapi, n)    # the page's calls
    path = _job(tmp_path / "job.pdf")
    out = str(tmp_path / "next.pdf")
    with pytest.raises(Exception, match="Type what"):
        webapi.aiapp_package(path, "  ", 0)
    pkg = webapi.aiapp_package(path, "cloud the verify notes", 0)["text"]
    assert pkg.startswith("[From QuantiSheet.") and "cloud the verify notes" \
        in pkg and "VERIFY IN FIELD" in pkg and '"actions"' in pkg
    answer = "```json\n" + json.dumps({"say": "Clouding it.", "actions": [
        {"do": "add_shape", "page": 1, "shape": "cloud",
         "around_text": "VERIFY IN FIELD", "comment": "RFI"},
        {"do": "add_note", "page": 1, "text": "Ask", "at": [50, 50]},
        {"do": "add_measurement", "page": 1, "type": "count",
         "points": [[10, 10]], "subject": "Door"},
        {"do": "add_note", "page": 9, "text": "x", "at": [1, 1]}]}) + "\n```"
    r = webapi.aiapp_check(path, answer)
    assert r["say"] == "Clouding it."
    assert [it["ok"] for it in r["items"]] == [True, True, False, False]
    assert "Check Takeoff" in r["items"][2]["error"]
    assert len(ac.markups(fitz.open(path))) == 0       # nothing yet
    done = webapi.aiapp_apply(path, out, answer, picks=[1],
                              request="cloud them")
    assert len(done["did"]) == 1 and os.path.isfile(out)
    d = fitz.open(out)
    ms = ac.markups(d)
    assert [m["author"] for m in ms] == ["AI (AI app)"]
    d.close()
    with pytest.raises(Exception, match="Nothing to change"):
        webapi.aiapp_apply(path, out, answer, picks=[3])
    # undo, from the step the page keeps
    step = json.loads(json.dumps(done["step"]))
    back = str(tmp_path / "back.pdf")
    res = webapi.aiapp_undo(out, back, step)
    assert res["undone"] and ac.markups(fitz.open(back)) == []


def test_web_parts_are_wired():
    from tools import build_web_app as b
    assert "web-aiapps.js" in b.SCRIPTS
    src = open(os.path.join(ROOT, "tools", "build_web_app.py"),
               encoding="utf-8").read()
    assert src.count('"web-aiapps.js"') >= 2
    mods = open(os.path.join(ROOT, "tools", "web_modules.txt")).read().split()
    for m in ("app.aichange", "app.ai_package", "app.history"):
        assert m in mods
    js = open(os.path.join(ROOT, "web_app", "web-aiapps.js"),
              encoding="utf-8").read()
    for w in ('"aiapp_package"', '"aiapp_check"', '"aiapp_apply"',
              '"aiapp_undo"', "Copy for My AI App", "Make These Changes",
              "qsAiAppMenu", "qsWebAiApp"):
        assert w in js
    for f in ("web-phone.js", "web-space.js"):
        assert '"qsWebAiApp"' in open(os.path.join(ROOT, "web_app", f),
                                      encoding="utf-8").read()
