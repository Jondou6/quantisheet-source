"""Make the four Features and How-To Guides for this version: Windows,
Mac, Linux, and iPad and iPhone. Run it at every version bump (release checklist).

    python tools/build_guides.py [OUT_DIR] [--no-menus] [--no-ship]

1. Reads every menu command and ribbon button from the program itself
   (pytest tests/dump_menus_once.py, no window shown) and keeps it as
   docs/guide/menus/<version>.json, so chapter 8 lists what this version
   really has. --no-menus skips this.
2. Builds the four PDFs into OUT_DIR (default release/guides) from
   docs/guide/guide_src.txt (Windows, Mac and Linux) and guide_src_ios.txt
   (iPad and iPhone). docs/guide/platforms.json says which version each
   guide covers; the Mac guide leaves out what its version doesn't have.
3. Copies the Windows guide to app/data/help/, where the installer picks
   it up for Help > Features & How-To Guide (PDF). --no-ship skips this.

Needs: pypdf, and Node with Playwright's Chromium (docs/guide/render.js).
Nothing is sent anywhere. See docs/guide/README.md for how to add a
feature to the guides.
"""
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUIDE = os.path.join(ROOT, "docs", "guide")
SHIPPED = os.path.join(ROOT, "app", "data", "help",
                       "QuantiSheet-Features-and-How-To.pdf")


def dump_menus(version):
    """docs/guide/menus/<version>.json from the program's own menus."""
    env = dict(os.environ)
    env.setdefault("QT_QPA_PLATFORM", "offscreen")
    subprocess.run([sys.executable, "-m", "pytest", "-q", "-p",
                    "no:cacheprovider",
                    os.path.join("tests", "dump_menus_once.py")],
                   cwd=ROOT, env=env, check=True)
    dst = os.path.join(GUIDE, "menus", version + ".json")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(os.path.join(ROOT, ".run", "menus.json"), dst)
    return dst


def main(argv):
    flags = {a for a in argv if a.startswith("--")}
    rest = [a for a in argv if not a.startswith("--")]
    out = rest[0] if rest else os.path.join(ROOT, "release", "guides")
    sys.path.insert(0, GUIDE)
    import build
    version = build.app_version()
    if "--no-menus" not in flags:
        print("menus ->", dump_menus(version))
    made = build.build_all(out)
    if "--no-ship" not in flags:
        os.makedirs(os.path.dirname(SHIPPED), exist_ok=True)
        shutil.copyfile(made["windows"], SHIPPED)
        print("shipped with the program ->", SHIPPED)
    return made


if __name__ == "__main__":
    main(sys.argv[1:])
