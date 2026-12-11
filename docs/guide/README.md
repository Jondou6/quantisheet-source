# The Features and How-To Guides

Four PDFs, one per platform, made from the files in this folder:

| Guide | Written from | Version it covers |
|---|---|---|
| Windows | `guide_src.txt` | the program's version (`app/__init__.py`) |
| Mac | `guide_src.txt`, Mac lines and words | the program's version, like Windows (`platforms.json` > `mac` > `version` is `app`) |
| Linux | `guide_src.txt`, Linux lines and words | the program's version (`app/__init__.py`) |
| iPad and iPhone | `guide_src_ios.txt` | the program's version and the web stage (`WEB_STAGE` in `tools/build_web_app.py`) |
| Android | `guide_src_ios.txt`, Android lines and words | the same, with its own `store_build` |

## At every version bump

    python tools/build_guides.py

It reads the menus from the program, builds the five PDFs into
`release/guides/`, and copies the Windows, Mac and Linux ones to
`app/data/help/` (Help > Features & How-To Guide opens the one for the
computer it is on) and the iPad and iPhone one and the Android one to
`web_app/help/` (the web app's "Features & How-To Guide" button; the
Android app wraps the same web build and opens the Android one). The GitHub
workflow `.github/workflows/guides.yml` runs the same command when the
version, the guide sources or the web stage change, and keeps the
PDFs as the run's "feature-guides" download.

`tests/test_guides.py` fails when a version is bumped and the guides were
not brought up to date: the version's menus were not read, or its release
notes list something new that the guide never mentions.

## Adding a feature

Write it in `guide_src.txt`, in chapter 2 (one line) and chapter 4 (how to
use it), with the version in brackets at the end, as the other lines have:
`(1.1.62)`. Start the line with the version so guides for older builds
leave it out:

    [1.1.62] - **Tools > New Thing** does this and that (1.1.62).

The Mac guide covers the same version as the Windows one (Dec 11: every
Mac build is made from that version's code and carries its own guide), so
the line shows there too. Say plainly what the Mac does not have: give the
line a Mac wording with `{{!mac|...}}{{mac|...}}`, or keep it out with
`[!mac]`. The Mac App Store version has no Make Searchable (OCR) and no
PDF/A, runs no other program, and has no IT policies, printer or license
key. If a Mac build ever has to stay on an older version, put that version
in `platforms.json` > `mac` > `version`; the build stops if a guide would
name a later version than its own.

    [win] a line            Windows only          [mac] a line   Mac only
    [win 1.1.62] a line     both conditions       [!1.1.62]      before 1.1.62
    words {{win|for Windows}}{{mac|for the Mac}} inside a line
    @if mac ... @endif      a block of lines
    @img name.jpg | caption | 60%        a picture from img/ (made-up data only)
    @note words             a tinted box

In the Mac guide Ctrl is written Command, Alt is Option and PC is Mac,
except in lines and words written for the Mac. In the Linux guide the
keys stay and PC is written computer. `[linux]` and `{{linux|...}}` are
for Linux only; `[!mac]` is for Windows and Linux (OCR, for one).

For iPad and iPhone, write in `guide_src_ios.txt`. A tool the App Store
app doesn't have yet is marked with the web stage that added it:

    - **New Tool** does this.{{store<w6u| **Next update.**}}

The mark shows while `platforms.json` > `ios` > `store_build` is older
than that stage.

The Android guide is the same file. Its app wraps the same web build, so
it reads every line and "iPad" and "iPhone" are written tablet and phone
(`ANDROID_WORDS` in `build.py`). Where Android differs (opening, saving,
installing, no printing) write two lines, `[ios] ...` and `[android] ...`,
or `{{android|...}}` inside a line. Lines written for Android are left as
typed. Its "Next update" marks follow `platforms.json` > `android` >
`store_build`, the web build the released Android app is pinned to.

## When Apple approves a newer build

Change one line in `platforms.json` and run `python tools/build_guides.py`:

* Mac: nothing to change. Its guide follows the program's version.
* iPad and iPhone: `"store_build": "1.1.61-w6t"`. The "Next update" marks
  for tools up to that stage go away.
* Android, when a newer app is released: the same line under `android`.

## Files

* `build.py` - the builder (`python docs/guide/build.py check` reads every
  source without building).
* `platforms.json` - the five guides.
* `menus/<version>.json` - every menu command and ribbon button of that
  version, for chapter 8 (`tests/dump_menus_once.py` writes it).
* `img/` - the pictures. Only made-up plans, companies and jobs.
* `render.js` - Chromium (Playwright) prints the page as a PDF.
