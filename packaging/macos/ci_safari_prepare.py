"""Prepare the converter-generated Safari project (Dec 4, Mac port).

safari-web-extension-converter writes its own SafariWebExtensionHandler.
Replace that source with packaging/macos/safari/SafariWebExtensionHandler.swift,
copy the safari-native.js shim into the extension resources, and make the
generated core.js / direct.js use the shim when connectNative is missing.
Also set the extension bundle id to com.quantisheet.app.safari when we can
find its Info.plist.
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = os.path.join(ROOT, "packaging", "macos", "safari")
EXT_ID = "com.quantisheet.app.safari"


def _walk(root):
    for dirpath, _dirs, files in os.walk(root):
        for name in files:
            yield os.path.join(dirpath, name)


def replace_handler(project_root):
    ours = os.path.join(SRC, "SafariWebExtensionHandler.swift")
    found = []
    for path in _walk(project_root):
        if os.path.basename(path) == "SafariWebExtensionHandler.swift":
            shutil.copyfile(ours, path)
            found.append(path)
    return found


def install_shim(project_root):
    shim = os.path.join(SRC, "safari-native.js")
    copied = []
    for path in _walk(project_root):
        if os.path.basename(path) == "core.js":
            dest = os.path.join(os.path.dirname(path), "safari-native.js")
            shutil.copyfile(shim, dest)
            copied.append(dest)
            _patch_core(path)
        elif os.path.basename(path) == "direct.js":
            _patch_direct(path)
        elif os.path.basename(path) == "sw.js":
            _patch_sw(path)
    return copied


def _patch_core(path):
    text = open(path, encoding="utf-8").read()
    needle = """    try {
      this.port = chrome.runtime.connectNative(HOST);
    } catch (e) {
      this.dead = true;
      return;
    }
"""
    if needle not in text or "typeof SafariLine" in text:
        return
    repl = """    if (!chrome.runtime || !chrome.runtime.connectNative) {
      if (typeof SafariLine === "function") {
        const safari = new SafariLine();
        this.ask = (msg) => safari.ask(msg);
        this.close = () => safari.close();
        this.dead = safari.dead;
      } else {
        this.dead = true;
      }
      return;
    }
    try {
      this.port = chrome.runtime.connectNative(HOST);
    } catch (e) {
      this.dead = true;
      return;
    }
"""
    open(path, "w", encoding="utf-8").write(text.replace(needle, repl, 1))


def _patch_direct(path):
    text = open(path, encoding="utf-8").read()
    old = 'if (!chrome.runtime.connectNative) return { ok: false, noApp: true };'
    new = ('if (!(chrome.runtime && chrome.runtime.connectNative) && '
           'typeof SafariLine !== "function") return { ok: false, noApp: true };')
    if old in text:
        open(path, "w", encoding="utf-8").write(text.replace(old, new, 1))


def _patch_sw(path):
    text = open(path, encoding="utf-8").read()
    old = 'importScripts("core.js", "direct.js", "page.js");'
    new = 'importScripts("core.js", "safari-native.js", "direct.js", "page.js");'
    if old in text and "safari-native.js" not in text:
        open(path, "w", encoding="utf-8").write(text.replace(old, new, 1))


def install_html_shim(project_root):
    """Popup, open page and viewer load core.js with a script tag, not
    importScripts. Add safari-native.js right after core.js."""
    changed = []
    for path in _walk(project_root):
        if not path.endswith(".html"):
            continue
        text = open(path, encoding="utf-8", errors="replace").read()
        if "core.js" not in text or "safari-native.js" in text:
            continue
        # Keep the relative prefix used by the core.js tag.
        import re
        def repl(m):
            prefix = m.group(1)
            return (m.group(0) + "\n" +
                    f'<script src="{prefix}safari-native.js"></script>')
        new, n = re.subn(
            r'<script src="([^"]*)core\.js"></script>', repl, text, count=1)
        if n:
            open(path, "w", encoding="utf-8").write(new)
            changed.append(path)
    return changed


def set_extension_bundle_id(project_root):
    """Best effort: extension Info.plist CFBundleIdentifier."""
    changed = []
    for path in _walk(project_root):
        if os.path.basename(path) != "Info.plist":
            continue
        if "Extension" not in path and "extension" not in path:
            continue
        # Don't rewrite with plutil here if missing; use plistlib
        import plistlib
        try:
            with open(path, "rb") as f:
                info = plistlib.load(f)
        except Exception:
            continue
        ext = info.get("NSExtension") or {}
        point = ext.get("NSExtensionPointIdentifier", "")
        if point != "com.apple.Safari.web-extension":
            continue
        if info.get("CFBundleIdentifier") != EXT_ID:
            info["CFBundleIdentifier"] = EXT_ID
            with open(path, "wb") as f:
                plistlib.dump(info, f)
            changed.append(path)
    return changed


def patch_appex(appex):
    """The converter leaves JS in the repo's browser_extension/ and
    xcodebuild copies it into the .appex at build time, so a walk of
    the generated Xcode project finds no core.js (run 47425290093,
    shims: 0). Patch the built bundle instead."""
    shims = install_shim(appex)
    html = install_html_shim(appex)
    print("appex shims:", len(shims))
    for s in shims:
        print(" ", s)
    print("appex html pages with shim:", len(html))
    if not shims:
        print("warning: no core.js in the appex; safari-native.js was not added")
        return 1
    return 0


def main(argv):
    if len(argv) >= 3 and argv[1] == "--appex":
        return patch_appex(argv[2])
    project_root = argv[1]
    handlers = replace_handler(project_root)
    shims = install_shim(project_root)
    html = install_html_shim(project_root)
    ids = set_extension_bundle_id(project_root)
    print("handlers replaced:", len(handlers))
    for h in handlers:
        print(" ", h)
    print("shims:", len(shims))
    print("html pages with shim:", len(html))
    print("extension bundle ids set:", len(ids))
    for i in ids:
        print(" ", i)
    if not handlers:
        print("warning: no SafariWebExtensionHandler.swift in the generated project")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
