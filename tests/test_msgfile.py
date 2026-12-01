"""Saved Outlook emails (.msg): the attachments are read directly
(app/msgfile.py), Nov 28. Made-up files only."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import msg_builder  # noqa: E402
from app import msgfile  # noqa: E402

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
BIG = PDF + b"%" + b" " * 9000 + b"\n%%EOF\n"       # past the small limit


def test_small_and_large_attachments_come_out_whole():
    raw = msg_builder.build([
        ("Made-up Addendum No 3.pdf", "MADE-U~1.PDF", PDF),
        ("Made-up Bid Set.pdf", "MADE-U~2.PDF", BIG),
        ("photo.png", "PHOTO.PNG", b"\x89PNG" + b"x" * 200),
        ("Forwarded note", "FORWAR~1", None)])       # an attached email
    got = msgfile.attachments(raw)
    assert [n for n, _d in got] == ["Made-up Addendum No 3.pdf",
                                    "Made-up Bid Set.pdf", "photo.png"]
    assert got[0][1] == PDF and got[1][1] == BIG
    assert len(got[2][1]) == 204


def test_old_style_names_and_many_attachments():
    files = [(f"Sheet {i}.pdf", f"SHEET{i}.PDF", PDF + bytes([65 + i]) * i)
             for i in range(12)]
    got = msgfile.attachments(msg_builder.build(files, unicode_names=False))
    assert [n for n, _d in got] == [f"SHEET{i}.PDF" for i in range(12)]
    assert all(d == f[2] for (_n, d), f in zip(got, files))


def test_agrees_with_another_reader_when_one_is_installed():
    olefile = pytest.importorskip("olefile")
    import io
    raw = msg_builder.build([("A.pdf", "A.PDF", PDF), ("B.pdf", "B.PDF",
                                                       BIG)])
    ole = olefile.OleFileIO(io.BytesIO(raw))
    for n, want in ((0, PDF), (1, BIG)):
        got = ole.openstream(
            [f"__attach_version1.0_#{n:08X}",
             "__substg1.0_37010102"]).read()
        assert got == want
    assert [d for _n, d in msgfile.attachments(raw)] == [PDF, BIG]


def test_damaged_files_stop_cleanly():
    raw = bytearray(msg_builder.build([("A.pdf", "A.PDF", BIG)]))
    for bad in (b"", b"not a compound file at all" * 40, bytes(raw[:700]),
                bytes(raw[:512]) + b"\xff" * 2048):
        with pytest.raises(msgfile.BadFile):
            msgfile.attachments(bad)
    # a chain made to loop on itself ends the read, it doesn't spin
    import struct
    fat_at = 512 * (1 + struct.unpack_from("<I", raw, 0x4C)[0])
    looped = bytearray(raw)
    for i in range(0, 512, 4):
        (v,) = struct.unpack_from("<I", looped, fat_at + i)
        if v not in (0xFFFFFFFE, 0xFFFFFFFF, 0xFFFFFFFD):
            struct.pack_into("<I", looped, fat_at + i, i // 4)   # to itself
    try:
        got = msgfile.attachments(bytes(looped))
    except msgfile.BadFile:
        got = []
    assert all(d != BIG for _n, d in got)
    # every single flipped byte in the header and tables: never a hang
    # or a crash other than BadFile
    for at in range(0, 1536, 7):
        b = bytearray(raw)
        b[at] ^= 0xFF
        try:
            msgfile.attachments(bytes(b))
        except msgfile.BadFile:
            pass


def test_a_saved_outlook_email_gives_up_its_pdfs(tmp_path):
    from app import emldrop
    import io
    import zipfile
    zb = io.BytesIO()
    with zipfile.ZipFile(zb, "w") as z:
        z.writestr("A-1.pdf", PDF)
    p = tmp_path / "Made-up invitation.msg"
    p.write_bytes(msg_builder.build([
        ("Plans.pdf", "PLANS.PDF", BIG), ("Set.zip", "SET.ZIP",
                                          zb.getvalue()),
        ("fake.pdf", "FAKE.PDF", b"MZ"), ("logo.png", "LOGO.PNG",
                                          b"\x89PNG")]))
    res = emldrop.extract(str(p), str(tmp_path / "dl"))
    assert res["error"] is None and res["left_out"] == 1
    assert sorted(os.listdir(tmp_path / "dl")) == ["Plans.pdf", "Set.zip"]
    assert open(tmp_path / "dl" / "Plans.pdf", "rb").read() == BIG
    # a damaged one says so and saves nothing
    bad = tmp_path / "bad.msg"
    bad.write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 100)
    res = emldrop.extract(str(bad), str(tmp_path / "dl2"))
    assert res["error"] == "not an email"
    assert not os.path.exists(tmp_path / "dl2")


def test_a_whole_email_handed_over_by_the_drag_needs_no_outlook(tmp_path):
    from app import outlookdrop as od, latedrop, emldrop
    from test_outlookdrop import Mime
    raw = msg_builder.build([("Plans.pdf", "PLANS.PDF", PDF)])
    m = Mime(["Made-up invitation.msg", "Other.msg"])
    m._d[f"{od.BYTES};index=0"] = raw
    m._d[f"{od.BYTES};index=1"] = b"not an email"
    paths, wait = od.save(m, str(tmp_path / "dl"))
    assert wait == [] and len(paths) == 1
    assert os.path.basename(os.path.dirname(paths[0])).startswith(
        latedrop.EML_TEMP)
    res = emldrop.extract(paths[0], str(tmp_path / "dl"))
    assert os.listdir(tmp_path / "dl") == ["Plans.pdf"]
    import shutil
    shutil.rmtree(os.path.dirname(paths[0]))
    # nothing handed over: Outlook is asked afterwards, as before
    assert od.save(Mime(["Made-up invitation.msg"]),
                   str(tmp_path / "dl")) == ([], [od.WHOLE])
    assert res["error"] is None
