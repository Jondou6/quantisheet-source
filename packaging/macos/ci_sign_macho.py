"""Sign every Mach-O file in QuantiSheet.app, inside-out, then frameworks.

Used by .github/workflows/macos-build.yml. Signing only *.dylib / *.so left
PyInstaller's ad-hoc signature on framework binaries and helpers (no
extension). codesign --verify accepts ad-hoc; notarytool rejected the DMG
(run 47397633361, submission 0a2459e1-23e4-4df3-9e27-b4071af6d42c).
"""
import os
import subprocess
import sys


def _mach_o(path):
    if os.path.islink(path) or not os.path.isfile(path):
        return False
    kind = subprocess.check_output(["file", "-b", path], text=True)
    return "Mach-O" in kind


def _sign(ident, path, label="signed"):
    subprocess.check_call([
        "codesign", "--force", "--timestamp", "--options", "runtime",
        "--sign", ident, path,
    ])
    print(label, path, flush=True)


def main(argv):
    ident = argv[1]
    root = argv[2] if len(argv) > 2 else "dist/QuantiSheet.app"
    mach = []
    fws = []
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames:
            if name.endswith(".framework"):
                fws.append(os.path.join(dirpath, name))
        for name in filenames:
            path = os.path.join(dirpath, name)
            if _mach_o(path):
                mach.append(path)
    # Deepest paths first so inner binaries are signed before their wrappers.
    for path in sorted(mach, key=lambda p: p.count(os.sep), reverse=True):
        _sign(ident, path)
    for path in sorted(fws, key=lambda p: p.count(os.sep), reverse=True):
        _sign(ident, path, "signed framework")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
