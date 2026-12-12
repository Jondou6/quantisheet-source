"""A markup an RFI was raised from shows the RFI's number and status, and
follows it (plan item 18, step 4). A made-up sheet."""
import fitz

from app import annotate, rfilog


def _sheet():
    d = fitz.open()
    p = d.new_page(width=800, height=600)
    a = p.add_rect_annot(fitz.Rect(100, 100, 300, 200))
    a.set_info(content="Is this wall rated?\nSee detail 4.")
    a.update()
    b = p.add_rect_annot(fitz.Rect(400, 100, 500, 200))
    b.set_info(content="Another note")
    b.update()
    return d


def _note(d, i=0):
    return list(annotate.iter_annots(d[0]))[i].info["content"]


def _raise(d, i=0):
    page = d[0]
    a = list(annotate.iter_annots(page))[i]
    return rfilog.add(d, "RFI", **rfilog.from_markup(d, 0, a))


def test_markup_gets_the_number_and_status_and_keeps_its_words():
    d = _sheet()
    it = _raise(d)
    assert it["number"] == "RFI-001"
    assert _note(d) == "[RFI-001 · Open]\nIs this wall rated?\nSee detail 4."
    assert it["question"] == "Is this wall rated?\nSee detail 4."
    assert _note(d, 1) == "Another note"            # nothing else touched


def test_status_change_shows_on_the_markup_once():
    d = _sheet()
    it = _raise(d)
    rfilog.update(d, it["id"], status="Answered", answer="Yes, 1 hour.")
    assert _note(d).startswith("[RFI-001 · Answered]\nIs this wall rated?")
    rfilog.update(d, it["id"], status="Closed")
    assert _note(d).count("[RFI-001") == 1
    assert _note(d).startswith("[RFI-001 · Closed]\n")


def test_deleting_the_rfi_takes_the_tag_off():
    d = _sheet()
    it = _raise(d)
    assert rfilog.delete(d, it["id"])
    assert _note(d) == "Is this wall rated?\nSee detail 4."


def test_a_second_rfi_from_the_same_markup_does_not_copy_the_tag():
    d = _sheet()
    _raise(d)
    two = _raise(d)
    assert two["question"] == "Is this wall rated?\nSee detail 4."
    assert _note(d).startswith("[RFI-002 · Open]\nIs this wall")


def test_markup_deleted_since_or_no_link_is_just_skipped():
    d = _sheet()
    it = _raise(d)
    page = d[0]
    page.delete_annot(list(annotate.iter_annots(page))[0])
    assert rfilog.update(d, it["id"], status="Closed")["status"] == "Closed"
    loose = rfilog.add(d, "Submittal", title="Example door hardware")
    assert loose["number"] == "SUB-001" and not rfilog.tag_markup(d, loose)


def test_old_logs_catch_up_and_it_survives_save_and_reopen(tmp_path):
    d = _sheet()
    it = _raise(d)
    page = d[0]
    a = list(annotate.iter_annots(page))[0]
    a.set_info(content="Is this wall rated?")       # as before tags existed
    a.update()
    assert rfilog.sync_markups(d) == 1 and rfilog.sync_markups(d) == 0
    f = str(tmp_path / "s.pdf")
    d.save(f)
    e = fitz.open(f)
    assert _note(e) == "[RFI-001 · Open]\nIs this wall rated?"
    rfilog.update(e, it["id"], status="Answered")
    assert _note(e).startswith("[RFI-001 · Answered]")
