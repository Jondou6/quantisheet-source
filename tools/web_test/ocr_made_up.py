"""Made-up PDFs for tools/web_test/ocr_run.js (Make Searchable on the web).

    python tools/web_test/ocr_made_up.py OUT_DIR

writes OUT_DIR/Made-up Scans.pdf, 7 pages, each a different case:
    1  typed text (its own text: must be left exactly as it is)
    2  a scanned page of words (no text layer: read it)
    3  a scanned sheet turned with /Rotate 90 (read as shown)
    4  a photo-like page (skipped unless typed)
    5  blank (nothing to read)
    6  a scan with a typed stamp on it (only new words added)
    7  a scan of scribbles (nothing readable: reported, not marked)
Needs PyMuPDF and Pillow (Pillow's own font, so it runs anywhere).
"""
import io
import random
import sys

import fitz
from PIL import Image, ImageDraw, ImageFilter, ImageFont

DPI = 200
W, H = int(8.5 * DPI), int(11 * DPI)

LINES = [
    "MADE-UP ADDENDUM NO. 3",
    "SECTION 03 30 00 CAST-IN-PLACE CONCRETE",
    "Provide 4000 PSI concrete for footings and walls.",
    "Bid opening moved to January 14 at 2:00 PM.",
    "Liquidated damages are 500 dollars per day.",
    "Contractor shall carry builders risk insurance.",
]
SHEET = ["MADE-UP SITE PLAN SHEET C-101", "NEW 8 INCH WATER MAIN",
         "MATCH EXISTING GRADE", "SCALE 1 INCH = 40 FEET"]


def font(size):
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                     # an old Pillow: a TTF it has
        return ImageFont.truetype("DejaVuSans.ttf", size)


def scan_image(lines, w=W, h=H, size=44, skew=0.4, seed=1):
    rnd = random.Random(seed)
    img = Image.new("L", (w, h), 250)
    d = ImageDraw.Draw(img)
    y = 180
    for ln in lines:
        d.text((150, y), ln, fill=20, font=font(size))
        y += int(size * 2.2)
    # scanner look: a little skew, blur and speckle
    img = img.rotate(skew, resample=Image.BICUBIC, fillcolor=250)
    img = img.filter(ImageFilter.GaussianBlur(0.6))
    px = img.load()
    for _ in range(w * h // 400):
        px[rnd.randrange(w), rnd.randrange(h)] = rnd.choice((30, 200))
    return img


def png(img):
    b = io.BytesIO()
    img.save(b, "PNG")
    return b.getvalue()


def image_page(doc, img, width=612, height=792):
    p = doc.new_page(width=width, height=height)
    p.insert_image(p.rect, stream=png(img))
    return p


def main(out):
    doc = fitz.open()
    # 1 typed
    p = doc.new_page()
    y = 90
    for ln in ["MADE-UP TYPED PAGE ONE", "This page has its own text.",
               "It must come back exactly as it was."] * 3:
        p.insert_text((72, y), ln, fontsize=14)
        y += 24
    # 2 scanned words
    image_page(doc, scan_image(LINES))
    # 3 a landscape sheet scanned sideways, shown upright by /Rotate 90
    sheet = scan_image(SHEET, w=H, h=W, size=56, seed=3)
    p = image_page(doc, sheet.rotate(90, expand=True))
    p.set_rotation(90)
    # 4 photo-like
    rnd = random.Random(4)
    ph = Image.new("L", (W // 4, H // 4))
    ph.putdata([min(255, max(0, 128 + int(60 * ((x + y) % 50 - 25) / 25)
                                + rnd.randint(-30, 30)))
                for y in range(H // 4) for x in range(W // 4)])
    image_page(doc, ph)
    # 5 blank
    doc.new_page()
    # 6 a scan with a typed stamp
    p = image_page(doc, scan_image(["MADE-UP RFI RESPONSE 12",
                                    "Use galvanized anchor bolts at grid B."],
                                   seed=6))
    p.insert_text((400, 760), "RECEIVED DEC 08", fontsize=12, color=(0.8, 0, 0))
    # 7 scribbles: ink, but no words
    img = Image.new("L", (W, H), 250)
    d = ImageDraw.Draw(img)
    rnd = random.Random(7)
    for _ in range(60):
        pts = [(rnd.randrange(W), rnd.randrange(H)) for _ in range(4)]
        d.line(pts, fill=40, width=5)
    image_page(doc, img)
    doc.save(out + "/Made-up Scans.pdf")


if __name__ == "__main__":
    main(sys.argv[1])
