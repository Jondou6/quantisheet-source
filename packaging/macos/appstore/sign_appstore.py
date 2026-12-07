"""Sign QuantiSheet.app for the Mac App Store (or ad hoc, for the CI
sandbox test), inside-out.

    python3 sign_appstore.py IDENTITY APP ENTITLEMENTS [--profile P]
                             [--appex-entitlements E] [--appex-profile P]

IDENTITY "-" signs ad hoc (no timestamp). Every Mach-O file is signed
deepest first; executables other than the app's own get the "inherit"
entitlements (they run in the app's sandbox); libraries get none. Then
frameworks, then any Safari .appex (with its own entitlements and
profile, or removed when there is no profile for it in a real signing),
then the app with ENTITLEMENTS and its provisioning profile embedded as
Contents/embedded.provisionprofile. No hardened runtime: the Mac App
Store doesn't use it, and the sandbox is what it checks.
"""
import argparse
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
INHERIT = os.path.join(HERE, "inherit.entitlements")


def _kind(path):
    if os.path.islink(path) or not os.path.isfile(path):
        return ""
    return subprocess.check_output(["file", "-b", path], text=True)


def _sign(ident, path, ent=None):
    cmd = ["codesign", "--force", "--sign", ident]
    if ident != "-":
        cmd.append("--timestamp")
    if ent:
        cmd += ["--entitlements", ent]
    cmd.append(path)
    subprocess.check_call(cmd)
    print("signed", path, "(entitlements: %s)" % os.path.basename(ent)
          if ent else "", flush=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("identity")
    ap.add_argument("app")
    ap.add_argument("entitlements")
    ap.add_argument("--profile")
    ap.add_argument("--appex-entitlements")
    ap.add_argument("--appex-profile")
    a = ap.parse_args(argv)
    app = a.app.rstrip("/")
    main_exe = os.path.join(app, "Contents", "MacOS",
                            os.path.basename(app)[:-len(".app")])
    plugins = os.path.join(app, "Contents", "PlugIns")
    appexes = []
    if os.path.isdir(plugins):
        for n in os.listdir(plugins):
            p = os.path.join(plugins, n)
            if not n.endswith(".appex"):
                continue
            if a.identity != "-" and not a.appex_profile:
                print("no profile for", n, "- left out of this build")
                shutil.rmtree(p)
                continue
            appexes.append(p)
        if not os.listdir(plugins):
            os.rmdir(plugins)
    mach, fws = [], []
    for dirpath, dirnames, filenames in os.walk(app):
        for n in dirnames:
            if n.endswith(".framework"):
                fws.append(os.path.join(dirpath, n))
        for n in filenames:
            p = os.path.join(dirpath, n)
            if os.path.abspath(p) == os.path.abspath(main_exe):
                continue
            k = _kind(p)
            if "Mach-O" in k:
                mach.append((p, "executable" in k))
    for p, is_exe in sorted(mach, key=lambda t: t[0].count(os.sep),
                            reverse=True):
        in_appex = any(p.startswith(x + os.sep) for x in appexes)
        _sign(a.identity, p, INHERIT if is_exe and not in_appex else None)
    for p in sorted(fws, key=lambda q: q.count(os.sep), reverse=True):
        _sign(a.identity, p)
    for x in appexes:
        if a.appex_profile:
            shutil.copyfile(a.appex_profile, os.path.join(
                x, "Contents", "embedded.provisionprofile"))
        _sign(a.identity, x, a.appex_entitlements)
    if a.profile:
        shutil.copyfile(a.profile, os.path.join(
            app, "Contents", "embedded.provisionprofile"))
    _sign(a.identity, app, a.entitlements)
    subprocess.check_call(["codesign", "--verify", "--deep", "--strict",
                           "--verbose=2", app])
    subprocess.check_call(["codesign", "-d", "--entitlements", "-", app])
    return 0


if __name__ == "__main__":
    sys.exit(main())
