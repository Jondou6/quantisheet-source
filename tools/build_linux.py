"""Build QuantiSheet for Linux: an AppImage, a .deb and a snap.

    python tools/build_linux.py                 everything
    python tools/build_linux.py program         only the program + its check
    python tools/build_linux.py pack            pack the program built before
    python tools/build_linux.py --only deb      one kind (appimage, deb, snap)

Run it on Linux (or in Ubuntu under WSL on a Windows PC) from a Python
that has requirements.txt, Modulor (tools/install_modulor.py) and
PyInstaller. Steps: PyInstaller one-folder build (quantisheet.spec) ->
mark it the Linux edition -> the built program's own check (opens a
drawing, auto rooms, Generate Set) -> pack. The results land in
release/linux/ with SHA256SUMS.txt:

    QuantiSheet-<version>-x86_64.AppImage   runs on any distro, no install
    quantisheet_<version>_amd64.deb         Ubuntu, Debian, Mint
    quantisheet_<version>_amd64.snap        the Snap Store

The Linux edition is the public source as it is: no license key and no
sign-in (app/betalicense.py, edition "linux"), like the app stores'
copies. It never updates itself.

Needs on the build computer: mksquashfs (squashfs-tools) for the AppImage
and the snap, dpkg-deb for the .deb, and for the AppImage the small
AppImage starter program (the "type 2 runtime") - give its file with
--runtime or APPIMAGE_RUNTIME (docs/LINUX.md says where it comes from).
A kind whose tool is missing is skipped and said so; the exit code is 1.

The build is as new as the computer it is made on: a program built on
Ubuntu 24.04 needs that or newer (the .deb says so itself).
"""
import argparse
import glob
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = os.path.join(ROOT, "packaging", "linux")
APP_ID = "com.quantisheet.QuantiSheet"
DEVELOPER = "Allstate Services LLC"     # as app/legal.py PUBLISHER (Jon, Dec 9)
BUILD = os.environ.get("QUANTISHEET_BUILD_DIR") or os.path.join(
    os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache"),
    "quantisheet-build")
RELEASE = os.path.join(ROOT, "release", "linux")
BUILD_ID = os.path.join(ROOT, "app", "build_id.py")
ICON_SIZES = (48, 64, 128, 256, 512)
KINDS = ("appimage", "deb", "snap")
# what the bundled Qt needs from the system and PyInstaller leaves there
DEB_DEPENDS = ("libgl1", "libegl1", "libfontconfig1", "libdbus-1-3",
               "libxcb-cursor0", "libxkbcommon-x11-0")
# Read Aloud (1.1.68): Lily plays through PulseAudio (libpulse0), the
# computer's own voices come from Speech Dispatcher
DEB_RECOMMENDS = ("xdg-utils", "tesseract-ocr", "ghostscript",
                  "libpulse0", "speech-dispatcher")


def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)


def sh(cmd, **kw):
    log("$", " ".join(cmd))
    p = subprocess.run(cmd, capture_output=True, text=True,
                       errors="replace", **kw)
    if p.returncode != 0:
        raise RuntimeError(f"failed (exit {p.returncode}): {cmd[0]}\n"
                           + ((p.stdout or "") + (p.stderr or ""))[-3000:])
    return p.stdout


def version():
    ns = {}
    with open(os.path.join(ROOT, "app", "__init__.py"),
              encoding="utf-8") as f:
        exec(f.read().split("try:")[0], ns)               # noqa: S102
    return ns["__version__"]


def commit():
    """The commit being built ("78d163b", "+changes" when the folder has
    uncommitted changes), or "" without git."""
    try:
        sha = subprocess.run(["git", "rev-parse", "--short=7", "HEAD"],
                             cwd=ROOT, capture_output=True, text=True,
                             timeout=30).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain",
                                "--untracked-files=no"], cwd=ROOT,
                               capture_output=True, text=True,
                               timeout=60).stdout.strip()
    except Exception:                                     # noqa: BLE001
        return ""
    return sha + "+changes" if sha and dirty else sha


def program_dir():
    return os.path.join(BUILD, "dist", "QuantiSheet")


def stamp_linux(app_dir, ver):
    """Mark the built program the Linux edition (app/betalicense.py)."""
    found = glob.glob(os.path.join(app_dir, "**", "app", "data",
                                   "beta_pubkey.txt"), recursive=True)
    if not found:
        raise RuntimeError("the built program has no app/data folder")
    data = os.path.dirname(found[0])
    for private in ("contacts.sealed", "company_sender.json",
                    "company_dropbox.json"):
        if os.path.exists(os.path.join(data, private)):
            raise RuntimeError(f"{private} is in the build: the Linux copy "
                               "is public and must not carry it")
    with open(os.path.join(data, "build.json"), "w", encoding="utf-8") as f:
        json.dump({"edition": "linux", "version": ver}, f)


def build_program(ver):
    if os.path.isfile(os.path.join(ROOT, "app", "onboard.py")):
        raise RuntimeError(
            "app/onboard.py (the in-house sign-in) is in this folder: "
            "build the Linux copy from a clean checkout of the public "
            "source, which doesn't have it")
    os.makedirs(BUILD, exist_ok=True)
    with open(BUILD_ID, encoding="utf-8") as f:
        before = f.read()
    try:
        with open(BUILD_ID, "w", encoding="utf-8") as f:
            f.write(re.sub(r"^BUILD = .*$", f"BUILD = {commit()!r}", before,
                           flags=re.M))
        sh([sys.executable, "-m", "PyInstaller", "--clean", "--noconfirm",
            "--distpath", os.path.join(BUILD, "dist"),
            "--workpath", os.path.join(BUILD, "work"),
            os.path.join(ROOT, "quantisheet.spec")], cwd=ROOT)
    finally:
        with open(BUILD_ID, "w", encoding="utf-8") as f:
            f.write(before)
    stamp_linux(program_dir(), ver)


def check_program():
    """The built program's own check (app/main.py _smoke): every line ok,
    it says it is the Linux edition and asks for no key."""
    exe = os.path.join(program_dir(), "QuantiSheet")
    home = tempfile.mkdtemp(prefix="quantisheet-check-")
    out = os.path.join(home, "check.json")
    env = dict(os.environ, HOME=home, QUANTISHEET_SMOKE=out,
               QT_QPA_PLATFORM="offscreen")
    try:
        p = subprocess.run([exe], env=env, capture_output=True, text=True,
                           errors="replace", timeout=600)
        if not os.path.isfile(out):
            raise RuntimeError("the built program didn't finish its check:\n"
                               + (p.stderr or "")[-2000:])
        with open(out, encoding="utf-8") as f:
            res = json.load(f)
        bad = [k for k, v in res["checks"].items() if not v.get("ok")]
        for k, v in res["checks"].items():
            log("   ", "ok " if v.get("ok") else "BAD", k,
                v.get("value", v.get("error", "")))
        if bad:
            raise RuntimeError("the built program's check failed: "
                               + ", ".join(bad))
        if res["checks"]["license required"]["value"]:
            raise RuntimeError("the Linux copy asks for a license key")
        info = subprocess.run([exe, "--json", "version"], env=env,
                              capture_output=True, text=True, timeout=120)
        if '"linux"' not in info.stdout:
            raise RuntimeError("the built program doesn't say it is the "
                               "Linux edition: " + info.stdout[-300:])
    finally:
        shutil.rmtree(home, ignore_errors=True)


def icons(dest_hicolor):
    """icon.png (1024 px) in the sizes desktops ask for."""
    from PIL import Image
    src = Image.open(os.path.join(ROOT, "icon.png")).convert("RGBA")
    for n in ICON_SIZES:
        d = os.path.join(dest_hicolor, f"{n}x{n}", "apps")
        os.makedirs(d, exist_ok=True)
        src.resize((n, n), Image.LANCZOS).save(
            os.path.join(d, APP_ID + ".png"))


def metainfo(ver, date=None):
    """The software centers' description, with this version in it."""
    with open(os.path.join(PKG, APP_ID + ".metainfo.xml"),
              encoding="utf-8") as f:
        return f.read().replace("@VERSION@", ver).replace(
            "@DATE@", date or time.strftime("%Y-%m-%d"))


def share_tree(share, ver):
    """The launcher, icons and store description under a .../share."""
    for sub in ("applications", "metainfo"):
        os.makedirs(os.path.join(share, sub), exist_ok=True)
    shutil.copy2(os.path.join(PKG, APP_ID + ".desktop"),
                 os.path.join(share, "applications", APP_ID + ".desktop"))
    with open(os.path.join(share, "metainfo", APP_ID + ".metainfo.xml"),
              "w", encoding="utf-8") as f:
        f.write(metainfo(ver))
    icons(os.path.join(share, "icons", "hicolor"))


def copy_program(dest):
    shutil.copytree(program_dir(), dest, symlinks=True)


def squash(folder, out, comp):
    if os.path.exists(out):
        os.remove(out)
    sh(["mksquashfs", folder, out, "-noappend", "-comp", comp, "-all-root",
        "-no-xattrs", "-no-progress"])


def make_appimage(ver, work, runtime):
    if not shutil.which("mksquashfs"):
        return None, "mksquashfs is not installed (squashfs-tools)"
    if not runtime or not os.path.isfile(runtime):
        return None, ("no AppImage starter program: give its file with "
                      "--runtime (docs/LINUX.md)")
    with open(runtime, "rb") as f:
        head = f.read()
    if head[:4] != b"\x7fELF":
        return None, f"{runtime} is not a program file"
    app = os.path.join(work, "QuantiSheet.AppDir")
    copy_program(os.path.join(app, "usr", "lib", "quantisheet"))
    share_tree(os.path.join(app, "usr", "share"), ver)
    shutil.copy2(os.path.join(PKG, "AppRun"), os.path.join(app, "AppRun"))
    os.chmod(os.path.join(app, "AppRun"), 0o755)
    # an AppImage keeps its launcher and icon at the top as well
    shutil.copy2(os.path.join(PKG, APP_ID + ".desktop"),
                 os.path.join(app, APP_ID + ".desktop"))
    big = os.path.join(app, "usr", "share", "icons", "hicolor", "256x256",
                       "apps", APP_ID + ".png")
    shutil.copy2(big, os.path.join(app, APP_ID + ".png"))
    os.symlink(APP_ID + ".png", os.path.join(app, ".DirIcon"))
    sq = os.path.join(work, "appimage.squashfs")
    squash(app, sq, "zstd")
    out = os.path.join(RELEASE, f"QuantiSheet-{ver}-x86_64.AppImage")
    with open(out, "wb") as o:
        o.write(head)
        with open(sq, "rb") as f:
            shutil.copyfileobj(f, o)
    os.chmod(out, 0o755)
    return out, ""


def deb_control(ver, size_kb, libc):
    return "\n".join([
        "Package: quantisheet",
        f"Version: {ver}",
        "Section: graphics",
        "Priority: optional",
        "Architecture: amd64",
        f"Maintainer: {DEVELOPER} <support@quantisheet.com>",
        f"Installed-Size: {size_kb}",
        "Depends: " + ", ".join((f"libc6 (>= {libc})",) + DEB_DEPENDS),
        "Recommends: " + ", ".join(DEB_RECOMMENDS),
        "Homepage: https://quantisheet.com/",
        "Description: Construction takeoff and PDF editing",
        " Take off lengths, areas and counts on plan PDFs, mark them up,",
        " edit, fill and sign, and estimate the job. Works offline, with",
        " no account.",
        ""])


def tree_kb(folder):
    total = 0
    for base, _dirs, files in os.walk(folder):
        for f in files:
            p = os.path.join(base, f)
            if not os.path.islink(p):
                total += os.path.getsize(p)
    return total // 1024 + 1


def make_deb(ver, work):
    if not shutil.which("dpkg-deb"):
        return None, "dpkg-deb is not installed"
    root = os.path.join(work, "deb")
    copy_program(os.path.join(root, "opt", "quantisheet"))
    share_tree(os.path.join(root, "usr", "share"), ver)
    os.makedirs(os.path.join(root, "usr", "bin"))
    os.symlink("/opt/quantisheet/QuantiSheet",
               os.path.join(root, "usr", "bin", "quantisheet"))
    doc = os.path.join(root, "usr", "share", "doc", "quantisheet")
    os.makedirs(doc)
    with open(os.path.join(doc, "copyright"), "w", encoding="utf-8") as f:
        f.write(f"QuantiSheet\nCopyright (C) 2026 {DEVELOPER}.\n"
                "License: GNU Affero General Public License, version 3\n"
                "Source: https://github.com/Jondou6/quantisheet-source\n"
                "The licenses of the libraries inside are listed in the "
                "program under Help > Third-Party Licenses.\n")
    size = tree_kb(root)
    os.makedirs(os.path.join(root, "DEBIAN"))
    libc = platform.libc_ver()[1] or "2.39"
    with open(os.path.join(root, "DEBIAN", "control"), "w",
              encoding="utf-8") as f:
        f.write(deb_control(ver, size, libc))
    out = os.path.join(RELEASE, f"quantisheet_{ver}_amd64.deb")
    sh(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", root, out])
    return out, ""


# the C library itself: the snap's base (core24) has it, and it must be
# the base's own
GLIBC = ("libc.so.6", "libm.so.6", "libdl.so.2", "libpthread.so.0",
         "librt.so.1", "libresolv.so.2", "libutil.so.1", "libnsl.so.1",
         "libanl.so.1", "ld-linux-x86-64.so.2")
SNAP_BASE_GLIBC = (2, 39)                 # core24 = Ubuntu 24.04


def outside_libs(folder, extra=()):
    """{name: path} of the system libraries the program files in `folder`
    load from outside it (ldd), without the C library. A name with path
    None is one this computer doesn't have either."""
    elf = []
    for base, _dirs, files in os.walk(folder):
        for f in files:
            p = os.path.join(base, f)
            if os.path.islink(p):
                continue
            if f.endswith(".so") or ".so." in f or (
                    os.access(p, os.X_OK) and "." not in f):
                elf.append(p)
    env = dict(os.environ, LD_LIBRARY_PATH=os.pathsep.join(
        [os.path.join(folder, "app", "_internal"), *extra]))
    found = {}
    inside = os.path.realpath(folder) + os.sep
    for i in range(0, len(elf), 60):
        out = subprocess.run(["ldd", *elf[i:i + 60]], capture_output=True,
                             text=True, errors="replace", env=env).stdout
        for line in out.splitlines():
            m = re.match(r"\s*(\S+) => (\S+)", line)
            if not m or m.group(1) in GLIBC:
                continue
            name, path = m.group(1), m.group(2)
            if path == "not":
                found.setdefault(name, None)
            elif not os.path.realpath(path).startswith(inside):
                found[name] = path
    return found


def stage_system_libs(root):
    """A snap sees only its own files and its base, not the computer's
    libraries (Chief's test, Dec 9: ImportError, libGL.so.1 - the .deb
    gets these from its Depends, the snap had nothing). Copy every
    library the program loads from outside into the snap's lib/, where
    the launcher points, and check none is left outside."""
    lib = os.path.join(root, "lib")
    os.makedirs(lib, exist_ok=True)
    for _ in range(5):                    # a copied library's own needs
        need = {n: p for n, p in outside_libs(root, [lib]).items() if p}
        if not need:
            break
        for name, path in need.items():
            shutil.copy2(os.path.realpath(path), os.path.join(lib, name))
    left = outside_libs(root, [lib])
    if left:
        raise RuntimeError("the snap would start without: "
                           + ", ".join(sorted(left)))
    return sorted(os.listdir(lib))


def stage_system_data(root):
    """Keyboard layouts and font settings, for a base that has none (the
    launcher uses them only then)."""
    for src, dest in (("/usr/share/X11/xkb", "share/X11/xkb"),
                      ("/usr/share/X11/locale", "share/X11/locale"),
                      ("/etc/fonts", "etc/fonts")):
        if os.path.isdir(src):
            shutil.copytree(src, os.path.join(root, dest), symlinks=False,
                            ignore_dangling_symlinks=True)


def make_snap(ver, work):
    if not shutil.which("mksquashfs"):
        return None, "mksquashfs is not installed (squashfs-tools)"
    libc = tuple(int(x) for x in (platform.libc_ver()[1] or "0").split("."))
    if libc > SNAP_BASE_GLIBC:
        return None, ("this computer is newer than the snap's base (C "
                      f"library {platform.libc_ver()[1]}, base 2.39): "
                      "build the snap on Ubuntu 24.04")
    root = os.path.join(work, "snap")
    copy_program(os.path.join(root, "app"))
    staged = stage_system_libs(root)
    log("    system libraries put in the snap:", ", ".join(staged))
    stage_system_data(root)
    os.makedirs(os.path.join(root, "bin"))
    shutil.copy2(os.path.join(PKG, "snap-launcher.sh"),
                 os.path.join(root, "bin", "quantisheet"))
    os.chmod(os.path.join(root, "bin", "quantisheet"), 0o755)
    gui = os.path.join(root, "meta", "gui")
    os.makedirs(gui)
    with open(os.path.join(PKG, "snap.yaml"), encoding="utf-8") as f:
        text = "".join(ln for ln in f if not ln.startswith("#"))
    with open(os.path.join(root, "meta", "snap.yaml"), "w",
              encoding="utf-8") as f:
        f.write(text.replace("@VERSION@", ver))
    with open(os.path.join(PKG, APP_ID + ".desktop"),
              encoding="utf-8") as f:
        desk = f.read().replace("Icon=" + APP_ID,
                                "Icon=${SNAP}/meta/gui/icon.png")
    with open(os.path.join(gui, "quantisheet.desktop"), "w",
              encoding="utf-8") as f:
        f.write(desk)
    tmp = os.path.join(work, "snap-icons")
    icons(tmp)
    shutil.copy2(os.path.join(tmp, "256x256", "apps", APP_ID + ".png"),
                 os.path.join(gui, "icon.png"))
    out = os.path.join(RELEASE, f"quantisheet_{ver}_amd64.snap")
    if os.path.exists(out):
        os.remove(out)
    sh(["mksquashfs", root, out, "-noappend", "-comp", "xz", "-all-root",
        "-no-xattrs", "-no-fragments", "-no-progress"])
    return out, ""


def sums(files):
    lines = []
    for p in sorted(files):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        lines.append(f"{h.hexdigest()}  {os.path.basename(p)}")
    with open(os.path.join(RELEASE, "SHA256SUMS.txt"), "w",
              encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return lines


def pack(ver, only=None, runtime=None):
    os.makedirs(RELEASE, exist_ok=True)
    made, skipped = [], []
    with tempfile.TemporaryDirectory(prefix="pack-", dir=BUILD) as work:
        for kind in KINDS:
            if only and kind != only:
                continue
            log("packing the", kind)
            out, why = {"appimage": lambda: make_appimage(ver, work, runtime),
                        "deb": lambda: make_deb(ver, work),
                        "snap": lambda: make_snap(ver, work)}[kind]()
            if out:
                made.append(out)
                log("   ", os.path.basename(out),
                    f"{os.path.getsize(out) / 1e6:.0f} MB")
            else:
                skipped.append(kind)
                log("    SKIPPED:", why)
    for line in sums(glob.glob(os.path.join(RELEASE, "*.AppImage"))
                     + glob.glob(os.path.join(RELEASE, "*.deb"))
                     + glob.glob(os.path.join(RELEASE, "*.snap"))):
        log("   ", line)
    return made, skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("step", nargs="?", default="all",
                    choices=("all", "program", "pack"))
    ap.add_argument("--only", choices=KINDS)
    ap.add_argument("--runtime",
                    default=os.environ.get("APPIMAGE_RUNTIME"))
    a = ap.parse_args(argv)
    if not sys.platform.startswith("linux"):
        raise SystemExit("Run this on Linux (Ubuntu under WSL works).")
    if platform.machine() != "x86_64":
        raise SystemExit("Only 64-bit Intel/AMD builds are set up so far.")
    ver = version()
    log("QuantiSheet", ver, "for Linux")
    try:
        if a.step in ("all", "program"):
            build_program(ver)
            check_program()
        skipped = []
        if a.step in ("all", "pack"):
            if not os.path.isfile(os.path.join(program_dir(),
                                               "QuantiSheet")):
                raise RuntimeError("no built program yet: run the "
                                   "'program' step first")
            _made, skipped = pack(ver, a.only, a.runtime)
    except RuntimeError as e:
        log("BUILD FAILED:", e)
        return 1
    log("done" + (" (skipped: " + ", ".join(skipped) + ")"
                  if skipped else ""))
    return 1 if skipped else 0


if __name__ == "__main__":
    sys.exit(main())
