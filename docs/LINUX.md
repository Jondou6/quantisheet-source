# QuantiSheet for Linux

Three packages come out of one build (`tools/build_linux.py`):

| File | For | How people get it |
|---|---|---|
| `QuantiSheet-<version>-x86_64.AppImage` | Any distro | Download from quantisheet.com, mark it executable, double-click |
| `quantisheet_<version>_amd64.deb` | Ubuntu, Debian, Mint, Pop!_OS | Download from quantisheet.com, open it (or `sudo apt install ./quantisheet_<version>_amd64.deb`) |
| `quantisheet_<version>_amd64.snap` | The Snap Store | `sudo snap install quantisheet` once it is published |

All three hold the same program: the PyInstaller one-folder build that
`quantisheet.spec` makes, the same spec as Windows. 64-bit Intel/AMD only
so far.

## What the Linux copy is

- The public source as it is. No license key and no sign-in
  (`app/betalicense.py`, edition `linux`). The build stops if the
  in-house sign-in or the company contact list is in the folder.
- It never checks for, downloads or installs updates. People update by
  downloading the newer file; the Snap Store updates the snap.
- Settings and jobs are in `~/.quantisheet`, as on Windows and Mac. In
  the snap that folder is inside `~/snap/quantisheet/`.
- Opens PDFs from the file manager ("Open With") and `quantisheet://`
  links from the browser add-on. Help > Make QuantiSheet My Default PDF
  App sets it with the desktop's own `xdg-mime`.
- Not on Linux: the QuantiSheet Printer and sending through Outlook
  (both are Windows features; email drafts open in the mail program).
- OCR is built in (1.1.62). The distro's Tesseract is used instead when
  it is installed, and PDF/A with embedded fonts needs Ghostscript
  (`sudo apt install tesseract-ocr ghostscript`); the .deb recommends
  them, so apt installs them along with it.
- Saved passwords and AI keys go in the desktop's keyring (GNOME
  Keyring, KWallet) through `keyring`, as `app/secretstore.py` already
  does on a Mac.

## Building

On Linux, or in Ubuntu under WSL on the Windows PC:

    sudo apt install python3.12-venv squashfs-tools dpkg libpulse0 libspeechd2
    python3.12 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt "pyinstaller>=6.3,<7"
    python tools/install_modulor.py
    python tools/fetch_voice.py        # Lily, Read Aloud's voice (92 MB, once)
    python tools/build_linux.py --runtime /path/to/runtime-x86_64

Build from a clean checkout of the public source (no `app/onboard.py`).
The results and `SHA256SUMS.txt` land in `release/linux/`. The build runs
the program's own check first (opens a drawing, auto rooms, the drawing
process, Generate Set); every line must say `ok`.

`--runtime` is the AppImage starter, the small program at the front of
every AppImage that mounts it and starts QuantiSheet. It comes from the
AppImage project: <https://github.com/AppImage/type2-runtime/releases>
(file `runtime-x86_64`, MIT license). The 1.1.61 AppImage was made with
the one whose SHA-256 is
`617aa77314d57c8b8e4fae9c3f0b35af7b30d5529cb69e98f64f92510ed98a46`.
Without it the AppImage is skipped and the other two are still made.

The snap must be built on Ubuntu 24.04, its base: the build copies the
system libraries the program needs (libGL, libxcb, Wayland, and for Read
Aloud libpulse and libspeechd) from the build computer into the snap,
and stops if one would be missing. On a newer system the snap is
skipped. Inside the snap Read Aloud speaks with Lily; the computer's
own voices (Speech Dispatcher) can't be reached from a strict snap.

A build runs on the distro it was made on and newer ones. Built on
Ubuntu 24.04 it needs Ubuntu 24.04, Debian 13, Fedora 40 or newer. To
reach older systems, build on an older one.

## Checking a build by hand

    ./QuantiSheet-<version>-x86_64.AppImage --json version

says `"edition": "linux"` and `"key_required": false`. Then start it,
open Practice drawings, take off a length, save, and open the PDF again.

## Publishing

- **quantisheet.com**: put the AppImage, the .deb and `SHA256SUMS.txt`
  beside the Windows download. The source for the same version must be
  tagged in quantisheet-source first (`docs/PUBLIC_SOURCE.md`), as for
  every release.
- **Snap Store** (Jon's account, once): create a Snapcraft account at
  <https://snapcraft.io/account>, then on Linux or WSL:

      sudo snap install snapcraft --classic
      snapcraft export-login ~/.snapcraft-login   # WSL has no keyring
      export SNAPCRAFT_STORE_CREDENTIALS=$(cat ~/.snapcraft-login)
      snapcraft register quantisheet               # done Dec 10
      snapcraft upload --release=beta quantisheet_<version>_amd64.snap

  Beta first; stable after a run on a real Ubuntu desktop (WSL doesn't
  enforce confinement). The contact address and website go on the snap's
  listing page at snapcraft.io, not in `snap.yaml`: the store's review
  rejects `contact:` and `website:` in a packed snap.

  The store reviews the first upload automatically. The snap asks for
  the keyring (`password-manager-service`); that connection is not
  automatic, so until the store grants it people run
  `sudo snap connect quantisheet:password-manager-service` once, or
  QuantiSheet asks for the password each time. Ask for the automatic
  connection on <https://forum.snapcraft.io/c/store-requests>.
- **Flathub: not used.** Its rules (Dec 2026) do not accept a package
  file written with AI or a submission opened by an AI tool, and
  reviewers may refuse an app with much AI-written code.
