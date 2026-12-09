"""How Edit Text sees a PDF, in counts only (no words from the file):
python tools/diag_edit_units.py <glob under the folder> [page]
Prints the reader's blocks against the pieces Edit Text offers, what else
is on the page (form fields, typed notes), and tries an edit of every
one-line piece on a copy to see that every other piece is still there."""
import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


def _texts(page):
    from app import editunits
    us = editunits.units(page.get_text("dict"), tuple(page.rect))
    return us, [editunits.info(u) for u in us]


def main(a):
    import fitz
    from app import annotate
    path = sorted(glob.glob(os.path.join(ROOT, a[0])))[0]
    pno = int(a[1]) - 1 if len(a) > 1 else 0
    doc = fitz.open(path)
    page = doc[pno]
    blocks = [b for b in page.get_text("dict")["blocks"]
              if b.get("type", 0) == 0 and b.get("lines")]
    us, infos = _texts(page)
    print(f"page {pno + 1} of {doc.page_count}, rotation {page.rotation}")
    print(f"reader blocks: {len(blocks)}, most lines in one block: "
          f"{max((len(b['lines']) for b in blocks), default=0)}")
    print(f"edit pieces: {len(us)} ({sum(i['lines'] == 1 for i in infos)} "
          f"one-line, {sum(i['lines'] > 1 for i in infos)} paragraphs, "
          f"most lines in one piece: "
          f"{max((i['lines'] for i in infos), default=0)})")
    wid = list(page.widgets() or [])
    kinds = {}
    for an in page.annots() or []:
        kinds[an.type[1]] = kinds.get(an.type[1], 0) + 1
    print(f"form fields: {len(wid)} "
          f"({sum(bool((w.field_value or '').strip()) for w in wid)} filled)"
          f", notes and marks: {kinds or 'none'}")
    # which pieces sit on top of a form field (the field's own text)
    from app import editunits
    inside = [editunits.in_field(u, [tuple(w.rect) for w in wid])
              for u in us]
    print(f"pieces that are a form field's own value (filled in the "
          f"field, not edited as text): {sum(inside)}")
    us = [u for u, x in zip(us, inside) if not x]
    infos = [i for i, x in zip(infos, inside) if not x]
    flat = " ".join(page.get_text().split())
    norm = lambda t: " ".join(t.split())                   # noqa: E731
    base = {j for j, o in enumerate(infos) if norm(o["text"]) not in flat}
    for j in sorted(base):
        o = infos[j]
        print(f"  piece {j} can't be matched as it is ({o['lines']} lines, "
              f"{len(o['text'])} letters, hyphen joins: "
              f"{o['text'] != ' '.join(norm(o['rich_text']).split())}) - "
              "left out of the check")
    bad = tried = 0
    for k, i in enumerate(infos):
        if i["lines"] != 1:
            continue
        tried += 1
        d2 = fitz.open(path)
        p2 = d2[pno]
        ok = annotate.apply_op(d2, annotate.new_op(
            "replace_block", pno, rect=i["rect"], clear=i["clear"],
            text=i["text"] + " X", size=i["size"], font=i["font"],
            color=i["color"], bold=i["bold"], italic=i["italic"]))
        after = " ".join(p2.get_text().split())
        lost = [j for j, o in enumerate(infos)
                if j != k and j not in base
                and norm(o["text"]) not in after]
        if not ok or lost:
            bad += 1
            print(f"  piece {k}: ok={bool(ok)}, other pieces lost: "
                  f"{lost[:6]}")
        d2.close()
    print(f"edit of each one-line piece on a copy: {tried} tried, "
          f"{bad} disturbed something else")


if __name__ == "__main__":
    main(sys.argv[1:])
