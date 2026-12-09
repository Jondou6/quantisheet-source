"""Why Auto Scale found nothing on a sheet, in counts only (no words from
the drawings): python tools/diag_scale_none.py <glob under the folder>
Per sheet with no scale: words, whether the text came from OCR, and how
many times each kind of scale wording appears."""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
PATS = {
    "SCALE": r"\bSCALE\b",
    "nts": r"\b(N\.?T\.?S\.?|NOT\s+TO\s+SCALE)\b",
    "none/na": r"SCALE\s*:?\s*(NONE|N/?A)\b",
    "as-noted": r"AS\s+(SHOWN|NOTED|INDICATED)",
    "frac=": r"\d+\s*/\s*\d+\s*(\"|''|”|IN)?\s*=\s*1",
    "1\"=N'": r"\b1\s*(\"|''|”|IN(CH)?)\s*=\s*\d+",
    "N'=": r"=\s*\d+\s*('|FT|FEET)",
    "graphic": r"GRAPHIC\s+SCALE|SCALE\s+IN\s+FEET|BAR\s+SCALE",
    "full": r"FULL\s+(SIZE|SCALE)|\b1\s*:\s*\d+\b",
    "dims": r"\d+'\s*-?\s*\d+\s*(\"|''|”)",
}


def main(a):
    import fitz
    from app import acrobat, aitakeoff as ait, autoscale
    doc = fitz.open(sorted(glob.glob(os.path.join(ROOT, a[0])))[0])
    need = set(ait.ocr_needed(doc))
    if need:
        acrobat.make_searchable(doc, sorted(need), vertical=True)
    rows = autoscale.detect(doc, use_ocr=True)
    for r in rows:
        if r["status"] != "none":
            continue
        pg = doc[r["page"]]
        text = pg.get_text()
        flat = " ".join(text.split())
        counts = {k: len(re.findall(p, flat, re.I)) for k, p in PATS.items()}
        print(f"sheet {r['page'] + 1}: words {len(flat.split())}, "
              f"ocr {r['page'] in need}, size "
              f"{round(pg.rect.width / 72)}x{round(pg.rect.height / 72)} in, "
              f"lines {len(pg.get_drawings())}, why "
              f"{r.get('why') or r.get('note') or ''!r}, "
              + ", ".join(f"{k} {v}" for k, v in counts.items() if v))


if __name__ == "__main__":
    main(sys.argv[1:])
