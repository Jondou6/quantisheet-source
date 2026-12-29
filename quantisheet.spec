# -*- mode: python ; coding: utf-8 -*-
# Build with:  pyinstaller --clean --noconfirm quantisheet.spec
# Makes a one-folder build, dist/QuantiSheet/QuantiSheet.exe, which the
# installer (installer/quantisheet.iss, tools/build_installer.py) packages.
# On Linux the same spec makes dist/QuantiSheet/QuantiSheet, which
# tools/build_linux.py packs as an AppImage, a .deb and a snap.
# One folder starts in a second or two; a one-file exe unpacks ~400 MB to
# a temp folder on every start.
import os
import sys
from PyInstaller.utils.hooks import (collect_data_files,
                                     collect_dynamic_libs,
                                     collect_submodules, copy_metadata)

ROOT = SPECPATH            # folder containing this spec file

hidden = []
hidden += collect_submodules("app")             # loaded lazily by menus/CLI
hidden += collect_submodules("pyhanko")
hidden += collect_submodules("pyhanko_certvalidator")
hidden += collect_submodules("asn1crypto")
hidden += collect_submodules("ezdxf")      # DXF import/export
hidden += collect_submodules("pptx")       # PowerPoint export
hidden += collect_submodules("modulor")    # Generate Set drawing kernel
hidden += collect_submodules("shapely")    # envelope / site takeoff geometry
# the shared calculators (quanticalc, pip-installed; Dec 28: 0.6 loads its
# Stairs, Ramps, Egress and Retaining Walls code and drawings only when a
# tab is built, and QuantiCalc's own packages once left the package out).
# Not its AI connection (connect, mcp_server): QuantiSheet doesn't run it.
hidden += collect_submodules(
    "quanticalc", filter=lambda n: n.split(".")[-1] not in ("connect", "mcp_server"))
hidden += ["PySide6.QtSvgWidgets"]       # the Stairs, Ramp and Retaining Wall drawings
# the Cloud AI package is imported by name (app/ai/cloud.py), so PyInstaller
# can't see it: its name comes from app/extnames.py
sys.path.insert(0, ROOT)
from app import extnames as _ext                     # noqa: E402
hidden += collect_submodules(_ext.CLOUD_AI_SDK)
hidden += ["manifold3d"]
if sys.platform == "darwin":        # app/macstore.py imports it lazily
    hidden += ["Foundation", "AppKit", "objc", "certifi"]
# app/latedrop.py needs win32com.shell and win32com.server: the build
# finds them through app's own imports (checked in the 1.1.46 build)
hidden += ["PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
           "PySide6.QtPrintSupport", "PySide6.QtNetwork"]  # one window
# View > Read Aloud (Dec 10): Qt's speech part and its voices plugins
# (SAPI / WinRT on Windows, AVSpeech on macOS, Speech Dispatcher on Linux)
hidden += ["PySide6.QtTextToSpeech"]
# Lily, Read Aloud's own British voice (Dec 11, app/readaloud_lily.py):
# Kokoro run by onnxruntime, the words turned into sounds by espeak-ng
# (its library and data are inside espeakng_loader), played through
# Qt's QAudioSink. Her model is app/data/voice/kokoro-v1.0.int8.onnx,
# fetched by tools/fetch_voice.py before the build (app/data is packed
# whole, below); a build without it still works and reads with the
# computer's own voice.
hidden += ["PySide6.QtMultimedia", "kokoro_onnx", "onnxruntime",
           "espeakng_loader"]
hidden += collect_submodules("phonemizer")
hidden += ["websockets", "websockets.asyncio.client",
           "websockets.asyncio.server", "websockets.legacy.server",
           "websockets.legacy.client"]

datas = []
datas += collect_data_files("pyhanko")
datas += collect_data_files("pyhanko_certvalidator")
datas += collect_data_files("pptx")        # its default slide template
datas += collect_data_files("kokoro_onnx")       # Lily: the sounds' numbers
datas += collect_data_files("espeakng_loader")   # Lily: espeak-ng's data
datas += copy_metadata("kokoro-onnx")            # it reads its own version
# time zones travel with the program: a snap or a bare Linux has no zone
# files of its own, and pyhanko asks for one as it loads
try:
    import tzdata                                    # noqa: F401
    hidden += collect_submodules("tzdata")
    datas += collect_data_files("tzdata")
except ImportError:
    pass
# the phone web app served by the relay
datas += [(os.path.join(ROOT, "app", "collab", "web"),
           os.path.join("app", "collab", "web"))]
# the icons and splash are optional: a source snapshot without them still
# builds (the live folder has them)
if os.path.exists(os.path.join(ROOT, "icon.png")):  # window icon
    datas += [(os.path.join(ROOT, "icon.png"), ".")]
if os.path.exists(os.path.join(ROOT, "splash.png")):  # startup splash
    datas += [(os.path.join(ROOT, "splash.png"), ".")]
if os.path.exists(os.path.join(ROOT, "icon.ico")):  # sharp taskbar icon
    datas += [(os.path.join(ROOT, "icon.ico"), ".")]
datas += [(os.path.join(ROOT, "app", "data"), os.path.join("app", "data"))]

# research briefs, reviews, developer notes, private/ and claims-program /
# roof-report material (tools/ship_check.py lists it) must never ship (review 0.12.35 #21):
# stop the build if any is in what this spec packages
sys.path.insert(0, os.path.join(ROOT, "tools"))
import ship_check                                    # noqa: E402
_ship = []
for _src, _dest in datas:
    if not os.path.abspath(_src).startswith(os.path.abspath(ROOT)):
        continue                                     # third-party data
    if os.path.isdir(_src):
        for _base, _dirs, _files in os.walk(_src):
            _ship += [os.path.join(_dest, os.path.relpath(
                os.path.join(_base, _f), _src)) for _f in _files]
    else:
        _ship.append(os.path.join(_dest, os.path.basename(_src)))
for _base, _dirs, _files in os.walk(os.path.join(ROOT, "app")):
    _ship += [os.path.relpath(os.path.join(_base, _f), ROOT) for _f in _files]
ship_check.require_clean(_ship, "quantisheet.spec")
# nor any licensed, local-only price data (Import Your Own Price List)
ship_check.require_no_local_only(os.path.join(ROOT, "app", "data"),
                                 "quantisheet.spec")

icon_file = os.path.join(ROOT, "icon.ico")
if sys.platform == "darwin":
    icon_file = None        # PyInstaller wants .icns on macOS; skip it
elif not os.path.exists(icon_file):
    icon_file = None

a = Analysis(
    [os.path.join(ROOT, "quantisheet.py")],
    pathex=[ROOT],
    # manifold3d's wheel carries its own MSVC runtime DLL (review M11)
    binaries=(collect_dynamic_libs("manifold3d")
              + collect_dynamic_libs("espeakng_loader")),   # Lily
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "tkinter", "matplotlib", "IPython", "pytest",
        "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtQuick",
        # ClaimIT is a separate program with its own spec
        # (quantisheet_claims.spec); QuantiSheet only starts it as a process
        "quantisheet_claims",
    ],
    noarchive=False,
)

# Nov 25 (smaller installer): parts nothing in QuantiSheet uses - OpenCV's
# video reader (FFmpeg, 29 MB; drawings are read with imread/imdecode
# only), Pillow's AVIF photo plugin (7.5 MB; Pillow skips the format when
# it's missing) and Qt's translations of its own dialogs (6.7 MB; the
# program is in English)
DROP = ("opencv_videoio_ffmpeg", "_avif.", "translations" + os.sep)
# Linux (tools/build_linux.py): PyInstaller also picks up the build
# computer's GTK 3 for Qt's GTK look. A copy of one distro's GTK crashes
# on another, and QuantiSheet draws its own look anyway. (These names
# are never in a Windows build.)
DROP += ("libqgtk3", "libgtk-3", "libgdk-3")


def _keep(entry):
    name = entry[0].replace("/", os.sep).lower()
    return not any(d in name for d in DROP)


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="QuantiSheet",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,              # UPX breaks Qt libraries and trips antivirus
    console=False,          # the launcher attaches to a terminal for CLI use
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch="arm64" if sys.platform == "darwin" else None,
    codesign_identity=None,
    entitlements_file=None,
    icon=icon_file,
    version=os.path.join(ROOT, "installer", "version_info.txt")
    if os.path.exists(os.path.join(ROOT, "installer", "version_info.txt"))
    else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="QuantiSheet",
)

# macOS: wrap the one-folder build in QuantiSheet.app (Dec 4, Mac port).
# Windows/Linux builds stop above and are unchanged.
if sys.platform == "darwin":
    from app import __version__ as _qs_version

    _mac = os.path.join(ROOT, "packaging", "macos")
    _mac_icon = os.path.join(_mac, "QuantiSheet.icns")
    _entitlements = os.path.join(_mac, "entitlements.plist")
    # Mac App Store build (QS_MAC_STORE=1, .github/workflows/
    # macos-appstore.yml): sandbox entitlements, a build number App Store
    # Connect accepts (QS_BUNDLE_VERSION, rising with every upload) and
    # the export-compliance answer. Signing happens after the build
    # (packaging/macos/appstore/sign_appstore.py).
    _mas = os.environ.get("QS_MAC_STORE") == "1"
    if _mas:
        _entitlements = os.path.join(_mac, "appstore",
                                     "QuantiSheet.entitlements")
    # Developer ID signing happens after the build (codesign --deep, or
    # inside-out in CI); PyInstaller signs ad hoc unless an identity is
    # given here through QS_CODESIGN_IDENTITY.
    _identity = os.environ.get("QS_CODESIGN_IDENTITY") or None
    # BUNDLE inherits these from the COLLECT it wraps (which took them
    # from the EXE), so set them on both.
    _ent = _entitlements if os.path.exists(_entitlements) else None
    for _t in (exe, coll):
        _t.codesign_identity = _identity
        _t.entitlements_file = _ent

    app = BUNDLE(
        coll,
        name="QuantiSheet.app",
        icon=_mac_icon if os.path.exists(_mac_icon) else None,
        bundle_identifier="com.quantisheet.app",
        version=_qs_version,
        info_plist={
            "CFBundleName": "QuantiSheet",
            "CFBundleDisplayName": "QuantiSheet",
            # the developer and publisher (Finder > Get Info shows this;
            # the same name as Help > About, app/legal.py)
            "NSHumanReadableCopyright":
                "Copyright (C) 2026 Allstate Services LLC.",
            "CFBundleShortVersionString": _qs_version,
            "CFBundleVersion": (os.environ.get("QS_BUNDLE_VERSION") or
                                _qs_version) if _mas else _qs_version,
            "LSMinimumSystemVersion": "14.0",
            "LSApplicationCategoryType": "public.app-category.productivity",
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": False,
            # HTTPS, signatures and PDF passwords only: standard,
            # exempt encryption (App Store Connect export compliance)
            "ITSAppUsesNonExemptEncryption": False,
            # punch items: Record Voice Note (app/fieldpins_ui.py, Qt
            # Multimedia). macOS stops an app that asks for the microphone
            # without saying why.
            "NSMicrophoneUsageDescription":
                "QuantiSheet records voice notes for punch items when you "
                "tap Record Voice Note.",
            "CFBundleDocumentTypes": [
                {
                    # Editor, rank Default (Dec 7): Roger wants PDFs to
                    # open in QuantiSheet instead of another PDF reader. Finder > Get
                    # Info > Open with > Change All lists apps that declare
                    # the type; QuantiSheet edits and saves PDFs.
                    "CFBundleTypeName": "PDF Document",
                    "CFBundleTypeRole": "Editor",
                    "LSHandlerRank": "Default",
                    "LSItemContentTypes": ["com.adobe.pdf"],
                },
                {
                    "CFBundleTypeName": "QuantiSheet Tool Set",
                    "CFBundleTypeRole": "Editor",
                    "LSHandlerRank": "Owner",
                    "LSItemContentTypes": ["com.quantisheet.qstools"],
                },
            ],
            "UTExportedTypeDeclarations": [
                {
                    "UTTypeIdentifier": "com.quantisheet.qstools",
                    "UTTypeDescription": "QuantiSheet Tool Set",
                    "UTTypeConformsTo": ["public.data"],
                    "UTTypeTagSpecification": {
                        "public.filename-extension": ["qstools"],
                    },
                },
            ],
            "CFBundleURLTypes": [
                {
                    "CFBundleURLName": "com.quantisheet.link",
                    "CFBundleURLSchemes": ["quantisheet"],
                },
            ],
        },
    )
    if _mas:
        # the sandbox's helper copy (app/macstore.py helper_executable);
        # signed with packaging/macos/appstore/inherit.entitlements
        import shutil as _sh
        _macos_dir = os.path.join(DISTPATH, "QuantiSheet.app", "Contents",
                                  "MacOS")
        _sh.copy2(os.path.join(_macos_dir, "QuantiSheet"),
                  os.path.join(_macos_dir, "QuantiSheet Helper"))
