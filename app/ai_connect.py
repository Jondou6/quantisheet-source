"""Review > Connect AI Apps (Dec 29, 2026: the AI takeoff videos' gap 7,
"connect an AI app in one click"). Until now a person who wanted their
desktop AI app to read and mark their drawings through QuantiSheet's AI
connection (app/mcp_server.py) had to find that app's settings file and
type the JSON in docs/MCP_SERVER.md by hand. This writes it for them:

  * the Cloud AI desktop app: its local servers are under "mcpServers" in
    a JSON file in its own folder (app/extnames.py names it);
  * the Preset B desktop app: its local servers are [mcp_servers.<name>]
    tables in a TOML file it shares with its coding agent.

Each entry is the same command: this QuantiSheet with `mcp`, plus
`--allow-changes` when the person ticks it and one `--folder` for each
folder they name. Connect puts the entry in (keeping everything else in
the file, and a copy of the file as it was beside it), Disconnect takes it
out again, and test() starts the command exactly as the app will, asks it
for its tools and asks it what is open in QuantiSheet right now, so the
person knows it works before they restart the app.

Nothing here talks to the network, and nothing is changed until the
person clicks Connect. No Qt here (app/ai_connect_ui.py is the window).
"""
import glob
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import threading
import time

from . import extnames

log = logging.getLogger(__name__)

SERVER = "quantisheet"                     # the entry's name in each app
APPS = ("cloudai", "presetb")
LABEL = {"cloudai": "Cloud AI desktop app",
         "presetb": "Preset B desktop app"}
BACKUP = ".before-quantisheet"             # the file as it was, beside it


class ConnectError(Exception):
    """Something the person should be told, in their words."""


# ---- the command the apps run ------------------------------------------------

def command():
    """(program, the arguments before `mcp`) that start this QuantiSheet
    from another program. A path that stays put across updates where
    there is one: the AppImage file itself (not the folder it mounts at
    each start), the snap's command, the Store copy's app alias."""
    if not getattr(sys, "frozen", False):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        return sys.executable, [os.path.join(root, "quantisheet.py")]
    appimage = os.environ.get("APPIMAGE")
    if appimage and os.path.isfile(appimage):
        return appimage, []
    snap = os.environ.get("SNAP_NAME")
    if snap and os.environ.get("SNAP"):
        return f"/snap/bin/{snap}", []
    exe = sys.executable
    if os.name == "nt" and os.sep + "windowsapps" + os.sep in \
            os.path.normcase(exe):
        # the Store copy's folder can't be started by another program;
        # Windows' app alias for it can
        alias = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft",
                             "WindowsApps", os.path.basename(exe))
        if os.path.isfile(alias):
            return alias, []
    return exe, []


def server_args(folders=(), allow_changes=False):
    args = ["mcp"]
    if allow_changes:
        args.append("--allow-changes")
    for f in folders:
        if f and f.strip():
            args += ["--folder", os.path.abspath(os.path.expanduser(
                f.strip()))]
    return args


def entry(folders=(), allow_changes=False):
    """The {"command", "args"} every app is given."""
    prog, pre = command()
    return {"command": prog, "args": pre + server_args(folders,
                                                      allow_changes)}


def parse_args(args):
    """(folders, allow_changes) back out of an entry's args."""
    args = list(args or [])
    if "mcp" in args:
        args = args[args.index("mcp") + 1:]
    folders = [args[i + 1] for i, a in enumerate(args[:-1])
               if a == "--folder"]
    return folders, "--allow-changes" in args


# ---- where each app keeps its servers ----------------------------------------

def _app_data():
    if sys.platform == "win32":
        return os.environ.get("APPDATA") or os.path.expanduser(
            r"~\AppData\Roaming")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support")
    return os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser(
        "~/.config")


def config_paths(app):
    """The settings file(s) the app reads, most likely first. The Cloud
    AI app's Store copy on Windows keeps its own; both are written when
    both are there."""
    if app == "cloudai":
        paths = [os.path.join(_app_data(), extnames.CLOUD_AI_APP_DIR,
                              extnames.CLOUD_AI_APP_CONFIG)]
        if sys.platform == "win32":
            pk = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Packages",
                              extnames.CLOUD_AI_APP_PACKAGES, "LocalCache",
                              "Roaming", extnames.CLOUD_AI_APP_DIR)
            paths += [os.path.join(d, extnames.CLOUD_AI_APP_CONFIG)
                      for d in sorted(glob.glob(pk))]
        return paths
    if app == "presetb":
        home = os.environ.get(extnames.PRESET_B_APP_HOME_ENV) or \
            os.path.join(os.path.expanduser("~"), extnames.PRESET_B_APP_HOME)
        return [os.path.join(home, extnames.PRESET_B_APP_CONFIG)]
    raise ValueError(app)


def installed(app):
    """The app looks installed: its settings folder is there (it makes
    it the first time it starts)."""
    return any(os.path.isdir(os.path.dirname(p)) for p in config_paths(app))


def _targets(app):
    """The files Connect writes: those whose folder is there, else the
    first (its folder is made)."""
    paths = config_paths(app)
    have = [p for p in paths if os.path.isdir(os.path.dirname(p))]
    return have or paths[:1]


# ---- JSON (the Cloud AI app) -------------------------------------------------

def _read_json(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except FileNotFoundError:
        return {}
    except OSError as e:
        raise ConnectError(f"{path} can't be read ({e.strerror}).") from None
    if not text.strip():
        return {}
    try:
        data = json.loads(text)
    except ValueError:
        raise ConnectError(
            f"{path} isn't a settings file QuantiSheet can read safely, so "
            "it was left alone. Fix it in the app (or delete it) and try "
            "again, or use Copy the Setup.") from None
    if not isinstance(data, dict) or not isinstance(
            data.get("mcpServers", {}), dict):
        raise ConnectError(f"{path} isn't laid out as expected, so it was "
                           "left alone. Use Copy the Setup instead.")
    return data


def _json_entry(path):
    return (_read_json(path).get("mcpServers") or {}).get(SERVER)


def _write_json(path, data):
    _save(path, json.dumps(data, indent=2, ensure_ascii=False) + "\n")


# ---- TOML (the Preset B app) -------------------------------------------------

_HEAD = re.compile(r"^\s*\[\[?\s*(.+?)\s*\]\]?\s*(#.*)?$")


def _key(head):
    """A table header's dotted key without quotes or spaces."""
    parts = re.findall(r'"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|([^.\s]+)', head)
    return ".".join(a or b or c for a, b, c in parts)


def _ours(key):
    want = f"mcp_servers.{SERVER}"
    return key == want or key.startswith(want + ".")


def _strip_toml(text):
    """The file without the [mcp_servers.quantisheet] table (and its
    sub-tables), and whether it had one."""
    out, skip, had = [], False, False
    for line in text.splitlines(keepends=True):
        m = _HEAD.match(line)
        if m:
            skip = _ours(_key(m.group(1)))
            had = had or skip
        if not skip:
            out.append(line)
    return "".join(out), had


def _toml_str(s):
    # JSON's escapes (\\ \" \n \t \uXXXX) are TOML's basic-string escapes
    return json.dumps(str(s), ensure_ascii=False)


def toml_table(ent):
    return (f"# Added by QuantiSheet (Review > Connect AI Apps)\n"
            f"[mcp_servers.{SERVER}]\n"
            f"command = {_toml_str(ent['command'])}\n"
            f"args = [{', '.join(_toml_str(a) for a in ent['args'])}]\n"
            # a whole set can take a while to open; counting every symbol
            # across the sheets longer still
            "startup_timeout_sec = 60\n"
            "tool_timeout_sec = 300\n")


def _parse_toml(text):
    try:
        import tomllib
    except ImportError:                                   # Python < 3.11
        return None
    return tomllib.loads(text)


def _read_toml(path):
    try:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
    except FileNotFoundError:
        return ""
    except OSError as e:
        raise ConnectError(f"{path} can't be read ({e.strerror}).") from None
    try:
        _parse_toml(text)
    except ValueError:
        raise ConnectError(
            f"{path} isn't a settings file QuantiSheet can read safely, so "
            "it was left alone. Fix it in the app and try again, or use "
            "Copy the Setup.") from None
    return text


def _toml_entry(path):
    text = _read_toml(path)
    data = _parse_toml(text) if text else {}
    if data is None:                     # no reader: look for the header
        return {"command": "", "args": []} if _strip_toml(text)[1] else None
    return ((data or {}).get("mcp_servers") or {}).get(SERVER)


# ---- writing -----------------------------------------------------------------

def _save(path, text):
    """Write the file whole (a copy beside it first, once), so the app
    never reads half of it."""
    folder = os.path.dirname(path)
    try:
        os.makedirs(folder, exist_ok=True)
        if os.path.isfile(path) and not os.path.exists(path + BACKUP):
            shutil.copy2(path, path + BACKUP)
        tmp = path + ".qs-tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.replace(tmp, path)
    except OSError as e:
        raise ConnectError(
            f"QuantiSheet can't write {path} ({e.strerror or e}). On a "
            "computer where QuantiSheet is kept from other apps' files "
            "(the Mac App Store or snap copy), use Copy the Setup and paste "
            "it into the app yourself.") from None


def connect(app, folders=(), allow_changes=False):
    """Put QuantiSheet into the app's settings. Returns the files
    written. Everything else in them is kept."""
    for f in folders:
        if f and f.strip() and not os.path.isdir(
                os.path.expanduser(f.strip())):
            raise ConnectError(f"There is no folder {f.strip()} on this "
                               "computer. Pick one with Add Folder, or "
                               "leave the box empty.")
    ent = entry(folders, allow_changes)
    done = []
    for path in _targets(app):
        if app == "cloudai":
            data = _read_json(path)
            data.setdefault("mcpServers", {})[SERVER] = ent
            _write_json(path, data)
        else:
            text, _had = _strip_toml(_read_toml(path))
            text = text.rstrip("\n")
            text = (text + "\n\n" if text else "") + toml_table(ent)
            try:
                if _parse_toml(text) is not None and \
                        _parse_toml(text)["mcp_servers"][SERVER] != {
                            **ent, "startup_timeout_sec": 60,
                            "tool_timeout_sec": 300}:
                    raise ValueError("not what was meant")
            except (ValueError, KeyError, TypeError):
                raise ConnectError(f"{path} couldn't be updated safely, so "
                                   "it was left alone. Use Copy the Setup "
                                   "instead.") from None
            _save(path, text)
        done.append(path)
    return done


def disconnect(app):
    """Take QuantiSheet back out of the app's settings. Returns the files
    changed."""
    done = []
    for path in config_paths(app):
        if not os.path.isfile(path):
            continue
        if app == "cloudai":
            data = _read_json(path)
            if SERVER in (data.get("mcpServers") or {}):
                del data["mcpServers"][SERVER]
                _write_json(path, data)
                done.append(path)
        else:
            text, had = _strip_toml(_read_toml(path))
            if had:
                _save(path, text.rstrip("\n") + "\n" if text.strip()
                      else "")
                done.append(path)
    return done


def status(app):
    """{"installed", "connected", "path", "folders", "allow_changes",
    "stale"}: stale when the entry starts another QuantiSheet than this
    one (moved, or an old copy), so Connect should be clicked again."""
    out = {"installed": installed(app), "connected": False, "path": "",
           "folders": [], "allow_changes": False, "stale": False,
           "error": ""}
    for path in config_paths(app):
        try:
            ent = _json_entry(path) if app == "cloudai" else \
                _toml_entry(path)
        except ConnectError as e:
            out["error"] = str(e)
            continue
        if not isinstance(ent, dict):
            continue
        out.update(connected=True, path=path)
        args = ent.get("args") if isinstance(ent.get("args"), list) else []
        out["folders"], out["allow_changes"] = parse_args(args)
        want = entry(out["folders"], out["allow_changes"])
        out["stale"] = bool(ent.get("command")) and (
            os.path.normcase(str(ent.get("command"))) !=
            os.path.normcase(want["command"]) or args != want["args"])
        break
    return out


def setup_text(folders=(), allow_changes=False):
    """Copy the Setup: what to paste into an app QuantiSheet can't set up
    itself, in both layouts, with the three plain fields first."""
    ent = entry(folders, allow_changes)
    js = json.dumps({"mcpServers": {SERVER: ent}}, indent=2,
                    ensure_ascii=False)
    return ("QuantiSheet's AI connection (a local, also called stdio, MCP "
            "server)\n\n"
            f"Name:      {SERVER}\n"
            f"Command:   {ent['command']}\n"
            f"Arguments: {' '.join(_quote(a) for a in ent['args'])}\n\n"
            "Apps that take a JSON file:\n\n" + js + "\n\n"
            "Apps that take a TOML file:\n\n" + toml_table(ent))


def _quote(a):
    return f'"{a}"' if (" " in a or not a) else a


# ---- Test Connection ---------------------------------------------------------

def _hidden():
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}
    return {}


def run_server(ent, requests, timeout=60.0):
    """Start the entry's command as an app would and send it `requests`
    (JSON-RPC messages, one per line). Returns ({id: reply}, stderr). The
    server is stopped afterwards."""
    try:
        p = subprocess.Popen([ent["command"]] + list(ent["args"]),
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, **_hidden())
    except OSError as e:
        raise ConnectError(f"QuantiSheet couldn't be started from "
                           f"{ent['command']} ({e.strerror or e}).") from None
    replies, err = {}, []
    want = {r["id"] for r in requests if "id" in r}

    def read_out():
        for line in p.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict) and "id" in msg:
                replies[msg["id"]] = msg
            if want <= set(replies):
                return

    def read_err():
        for line in p.stderr:
            err.append(line.decode("utf-8", "replace"))

    t = threading.Thread(target=read_out, daemon=True)
    t.start()
    threading.Thread(target=read_err, daemon=True).start()
    try:
        for r in requests:
            p.stdin.write(json.dumps(r).encode("utf-8") + b"\n")
        p.stdin.flush()
    except OSError:
        pass
    t.join(timeout)
    try:
        p.stdin.close()
    except OSError:
        pass
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()
    return replies, "".join(err)[-2000:]


def test(folders=(), allow_changes=False, timeout=60.0, ent=None):
    """Test Connection: start QuantiSheet's AI server exactly as the apps
    will and ask it what it can do and what is open here. Returns
    {"ok": bool, "lines": [what to tell the person], "tools": [...],
    "open": [...] or None}."""
    ent = ent or entry(folders, allow_changes)
    reqs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
             "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                        "clientInfo": {"name": "QuantiSheet Test"}}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "open_pdfs", "arguments": {}}}]
    t0 = time.monotonic()
    try:
        replies, err = run_server(ent, reqs, timeout)
    except ConnectError as e:
        return {"ok": False, "lines": [str(e)], "tools": [], "open": None}
    secs = time.monotonic() - t0
    lines = []
    init = (replies.get(1) or {}).get("result")
    if not init:
        why = err.strip().splitlines()[-1] if err.strip() else \
            "it gave no answer"
        return {"ok": False, "tools": [], "open": None, "lines": [
            f"QuantiSheet's AI server didn't start properly ({why}).",
            "Check that QuantiSheet is installed where the setup points, "
            "and that your IT department hasn't turned AI off."]}
    tools = [t["name"] for t in ((replies.get(2) or {}).get("result") or {})
             .get("tools", [])]
    lines.append(f"QuantiSheet's AI server started and answered in "
                 f"{secs:.1f} seconds, with {len(tools)} tools.")
    lines.append("Changes: on. The AI app can add markups and "
                 "measurements; they are logged in Review > AI Changes "
                 "and can be undone, and measurements wait for you."
                 if "make_changes" in tools else
                 "Changes: off. The AI app can read your PDFs but not "
                 "change them.")
    res = (replies.get(3) or {}).get("result") or {}
    live = res.get("structuredContent")
    if live and live.get("connected"):
        n = len(live.get("open") or [])
        names = ", ".join(o.get("name") or "" for o in live["open"][:3])
        lines.append(
            "Live link: working. The AI app sees "
            + ("no open PDF right now." if not n else
               f"the PDF open here ({names}) and can read and mark it as "
               "you watch." if n == 1 else
               f"the {n} PDFs open here ({names}{', …' if n > 3 else ''}) "
               "and can read and mark them as you watch."))
    else:
        lines.append("Live link: not reached, so the AI app works on files "
                     "on disk only. Tick “Let AI apps work on the PDFs "
                     "open here” and keep QuantiSheet open.")
    folders_, _ = parse_args(ent["args"])
    if folders_:
        lines.append("Files on disk: only PDFs under " +
                     "; ".join(folders_) + " (and any PDF you have open "
                     "here).")
    return {"ok": True, "lines": lines, "tools": tools,
            "open": (live or {}).get("open")}
