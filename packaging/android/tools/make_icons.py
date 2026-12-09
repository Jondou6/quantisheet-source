#!/usr/bin/env python3
"""Make the Android launcher icon from the app's own icon (the iPhone and
iPad app's 1024 px picture). Needs Pillow. Run again only when the icon
changes; the PNGs it writes are kept in git.

    python3 packaging/android/tools/make_icons.py

Android cuts its own shape (circle, rounded square...) out of the middle
two thirds of a 108 dp picture, so the icon is drawn at about two thirds size on a canvas of
its own red: the document and the frame stay inside every shape and the
bevelled edge of the square icon is never seen.
"""
import os
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ANDROID = os.path.dirname(HERE)
SRC = os.path.join(os.path.dirname(ANDROID), "ipad", "QuantiSheetiPad",
                   "Assets.xcassets", "AppIcon.appiconset", "AppIcon-1024.png")
RES = os.path.join(ANDROID, "app", "src", "main", "res")
SIZES = {"mdpi": 108, "hdpi": 162, "xhdpi": 216, "xxhdpi": 324, "xxxhdpi": 432}


def main():
    icon = Image.open(SRC).convert("RGB")
    n = 1024
    # Only the icon's inside goes on the canvas: the frame with its tick
    # marks and the document (x 165-860, y 130-895 of the 1024 px icon),
    # without the square icon's bevelled rim. The canvas around it takes
    # the icon's own red, row by row, so no edge shows.
    scale = 0.68
    box = (165, 130, 860, 895)
    part = icon.crop(box)
    part = part.resize((round(part.width * scale), round(part.height * scale)), Image.LANCZOS)
    ox = round(n / 2 - (512 - box[0]) * scale)
    oy = round(n / 2 - (512 - box[1]) * scale)
    fore = Image.new("RGB", (n, n))
    for y in range(n):
        src_y = min(963, max(60, round(512 + (y - n / 2) / scale)))
        c = icon.getpixel((box[0] + 2, src_y))
        for x in range(n):
            fore.putpixel((x, y), c)
    fore.paste(part, (ox, oy))
    scaled_back = icon
    for name, px in SIZES.items():
        d = os.path.join(RES, "mipmap-" + name)
        os.makedirs(d, exist_ok=True)
        fore.resize((px, px), Image.LANCZOS).save(os.path.join(d, "ic_launcher_foreground.png"),
                                                    optimize=True)
    anyd = os.path.join(RES, "mipmap-anydpi")
    os.makedirs(anyd, exist_ok=True)
    with open(os.path.join(anyd, "ic_launcher.xml"), "w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="utf-8"?>\n'
                 '<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">\n'
                 '    <background android:drawable="@color/qs_icon_red" />\n'
                 '    <foreground android:drawable="@mipmap/ic_launcher_foreground" />\n'
                 '</adaptive-icon>\n')
    # the store's own 512 px icon (Play rounds the corners itself)
    store = os.path.join(ANDROID, "store")
    os.makedirs(store, exist_ok=True)
    scaled_back.resize((512, 512), Image.LANCZOS).save(os.path.join(store, "icon-512.png"), optimize=True)
    # what the launcher shows, for a look: circle and rounded square
    from PIL import ImageDraw
    look = Image.new("RGB", (2 * 700, 700), "white")
    vis = fore.crop((171, 171, 853, 853))
    for i, radius in enumerate((341, 150)):
        mask = Image.new("L", vis.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle((0, 0, vis.width - 1, vis.height - 1), radius, fill=255)
        look.paste(vis, (i * 700 + 9, 9), mask)
    look.save("/tmp/icon-look.png")
    print("icons written")


if __name__ == "__main__":
    main()
