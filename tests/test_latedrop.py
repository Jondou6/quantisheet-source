"""A file a browser-built mail program only hands over after the drop
(app/latedrop.py), Nov 28. Stand-ins for Windows; made-up files only.
The real Windows calls are checked on the PC by tools/diag_latedrop.py."""
import os

from app import latedrop as ld

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"


class Qt:
    """Qt's own drop handling: records what reaches it."""

    def __init__(self):
        self.calls = []

    def DragEnter(self, data, keys, pt, effect):          # noqa: N802
        self.calls.append("enter")
        return 5

    def DragOver(self, keys, pt, effect):                 # noqa: N802
        self.calls.append("over")
        return 5

    def DragLeave(self):                                  # noqa: N802
        self.calls.append("leave")

    def Drop(self, data, keys, pt, effect):               # noqa: N802
        self.calls.append("drop")
        return 5


class Api:
    def __init__(self, promise, paths=(), start_fails=False,
                 files_fail=False):
        self.promise, self.paths = promise, list(paths)
        self.start_fails, self.files_fail = start_fails, files_fail
        self.log = []

    def is_promise(self, data):
        return self.promise

    def start(self, data):
        if self.start_fails:
            raise OSError("no")
        self.log.append("start")
        return "op"

    def files(self, data):
        self.log.append("files")
        if self.files_fail:
            raise OSError("download failed")
        return self.paths

    def end(self, op, ok):
        self.log.append(("end", op, ok))


def _target(api, tmp_path):
    qt, later, opened, said = Qt(), [], [], []
    t = ld.Target(qt, api, later.append, opened.extend, said.append,
                  lambda: str(tmp_path / "dl"))
    return t, qt, later, opened, said


def test_every_other_drag_goes_to_qt_untouched(tmp_path):
    t, qt, later, opened, said = _target(Api(False), tmp_path)
    assert t.DragEnter("d", 1, (1, 2), 1) == 5
    assert t.DragOver(1, (1, 2), 1) == 5
    assert t.Drop("d", 0, (1, 2), 1) == 5
    t.DragEnter("d", 1, (1, 2), 1)
    t.DragLeave()
    assert qt.calls == ["enter", "over", "drop", "enter", "leave"]
    assert later == [] and opened == [] and said == []


def test_a_promised_file_is_asked_for_after_the_drop_and_opened(tmp_path):
    src = tmp_path / "sender" / "Made-up Addendum.pdf"
    src.parent.mkdir()
    src.write_bytes(PDF)
    other = tmp_path / "sender" / "photo.png"
    other.write_bytes(b"\x89PNG")
    fake = tmp_path / "sender" / "fake.pdf"
    fake.write_bytes(b"MZ")
    api = Api(True, [str(src), str(other), str(fake)])
    t, qt, later, opened, said = _target(api, tmp_path)
    assert t.DragEnter("d", 1, (1, 2), 1) == ld.COPY
    assert t.DragOver(1, (1, 2), 1) == ld.COPY
    assert t.Drop("d", 0, (1, 2), 1) == ld.COPY
    assert qt.calls == []                        # Qt never saw it
    assert api.log == ["start"] and len(later) == 1 and opened == []
    assert said == ["Getting the file from the email..."]
    later[0]()                                   # the sender's drag is over
    assert api.log == ["start", "files", ("end", "op", True)]
    assert [os.path.basename(p) for p in opened] == ["Made-up Addendum.pdf"]
    assert open(opened[0], "rb").read() == PDF
    assert os.path.dirname(opened[0]) == str(tmp_path / "dl")
    assert os.listdir(tmp_path / "dl") == ["Made-up Addendum.pdf"]
    assert src.exists()                          # the sender's file is left
    # the next drag starts clean
    api.promise = False
    assert t.DragEnter("d", 1, (1, 2), 1) == 5


def test_a_promise_that_is_not_kept_says_so_and_ends_the_step(tmp_path):
    api = Api(True, files_fail=True)
    t, qt, later, opened, said = _target(api, tmp_path)
    t.DragEnter("d", 1, (1, 2), 1)
    t.Drop("d", 0, (1, 2), 1)
    later[0]()
    assert opened == [] and api.log[-1] == ("end", "op", False)
    assert "No PDF came across" in said[-1]
    # the sender won't start: nothing is scheduled, and it says so
    api = Api(True, start_fails=True)
    t, qt, later, opened, said = _target(api, tmp_path)
    t.DragEnter("d", 1, (1, 2), 1)
    assert t.Drop("d", 0, (1, 2), 1) == 0
    assert later == [] and "didn't come across" in said[-1]
    # a drag that leaves is forgotten, and Qt is not told about it
    api = Api(True)
    t, qt, later, opened, said = _target(api, tmp_path)
    t.DragEnter("d", 1, (1, 2), 1)
    t.DragLeave()
    assert qt.calls == [] and t.mine is False
    # a check that blows up counts as "not a promise"
    api.is_promise = lambda d: 1 / 0
    assert t.DragEnter("d", 1, (1, 2), 1) == 5


def test_keep_takes_only_pdfs_and_zips_that_are_what_they_say(tmp_path):
    import zipfile
    s = tmp_path / "s"
    s.mkdir()
    (s / "A.pdf").write_bytes(PDF)
    (s / "B.PDF").write_bytes(PDF)
    (s / "fake.zip").write_bytes(b"not a zip")
    with zipfile.ZipFile(s / "set.zip", "w") as z:
        z.writestr("A-1.pdf", PDF)
    (s / "run.exe").write_bytes(b"MZ")
    got = ld.keep([str(s / n) for n in ("A.pdf", "B.PDF", "fake.zip",
                                        "set.zip", "run.exe", "gone.pdf")],
                  str(tmp_path / "dl"))
    assert sorted(os.path.basename(p) for p in got) == ["A.pdf", "B.pdf",
                                                        "set.zip"]
    assert sorted(os.listdir(tmp_path / "dl")) == ["A.pdf", "B.pdf",
                                                   "set.zip"]
    # the same name again keeps both
    again = ld.keep([str(s / "A.pdf")], str(tmp_path / "dl"))
    assert os.path.basename(again[0]) == "A (2).pdf"


def test_setting_up_never_breaks_a_window_that_cannot_have_it():
    class W:
        def winId(self):
            return 0
    assert ld.install(W(), lambda p: None, lambda t: None) is False
