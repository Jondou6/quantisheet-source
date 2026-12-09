#!/usr/bin/env python3
"""Write the made-up sample plan the Android checks and store pictures use
(the same drawing the iPhone and iPad tests draw: a 40 ft x 24 ft room at
1/4" = 1'-0" on a 17 x 11 in sheet). Plain Python, no libraries.

    python3 packaging/android/tools/make_sample_pdf.py [OUT.pdf]

Default OUT: packaging/android/app/src/debug/assets/Sample Plan A101.pdf
(debug builds only; a release build does not contain it).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT = os.path.join(os.path.dirname(HERE), "app", "src", "debug", "assets",
                       "Sample Plan A101.pdf")
W, H = 1224, 792


def text(x, y_top, size, s, font="F1"):
    s = s.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    return f"BT /{font} {size} Tf {x} {H - y_top - size} Td ({s}) Tj ET\n"


def line(x1, y1, x2, y2, w):
    return f"{w} w {x1} {H - y1} m {x2} {H - y2} l S\n"


def rect(x, y, w, h, lw):
    return f"{lw} w {x} {H - y - h} {w} {h} re S\n"


def circle(cx, cy, r):
    k = 0.5523 * r
    cy = H - cy
    return (f"1.5 w {cx + r} {cy} m "
            f"{cx + r} {cy + k} {cx + k} {cy + r} {cx} {cy + r} c "
            f"{cx - k} {cy + r} {cx - r} {cy + k} {cx - r} {cy} c "
            f"{cx - r} {cy - k} {cx - k} {cy - r} {cx} {cy - r} c "
            f"{cx + k} {cy - r} {cx + r} {cy - k} {cx + r} {cy} c S\n")


def build():
    c = "0 0 0 RG 0 0 0 rg\n"
    c += text(60, 40, 28, "SAMPLE PLAN A101 - FLOOR PLAN", "F2")
    c += text(60, 80, 16, "SCALE: 1/4\" = 1'-0\"   (room is 40 ft x 24 ft)")
    c += rect(160, 180, 720, 432, 6)
    c += line(520, 180, 520, 470, 4)
    c += line(160, 650, 880, 650, 1.5)
    c += text(500, 656, 16, "40'-0\"")
    c += text(300, 380, 16, "OFFICE")
    c += text(680, 380, 16, "SHOP")
    for x in (940, 1000, 1060, 1120):
        c += circle(x + 12, 312, 12)
    c += text(940, 340, 16, "FIXTURES (COUNT)")
    content = c.encode("latin-1")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        (f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Contents 4 0 R "
         f"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> >>").encode(),
        b"<< /Length %d >>\nstream\n" % len(content) + content + b"endstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>",
    ]
    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n" % (len(objs) + 1) + b"0000000000 65535 f \n"
    for off in offsets:
        out += b"%010d 00000 n \n" % off
    out += (b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
            % (len(objs) + 1, xref))
    return bytes(out)


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(build())
    print(path)
