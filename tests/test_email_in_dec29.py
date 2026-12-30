"""Email In, Dec 29 (gap 35): plans emailed to your own plus address (or
saved into a folder by your mail program) are taken off on this PC, wait
for your check, and only then go back - opened for a last look, with the
Excel takeoff and a Review Copy (no unit prices). The mailbox is only
read. Every drawing and email here is made up."""
import email.message
import io
import os
import sys
import zipfile

import fitz
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from app import emailin, mail                                     # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from test_aitakeoff_accuracy import device_sheet                  # noqa: E402

ME = "pat.madeup@example.com"


def _plans():
    d = fitz.open()
    device_sheet(d, "E-101", 6, "09/23/26")
    device_sheet(d, "E-201", 3, "09/23/26")
    return d.tobytes()


def _mail(to=None, frm="gc@madeupbuilders.example", subject="Plans for "
          "Made-Up Clinic", files=None, body="Need the outlets counted."):
    m = email.message.EmailMessage()
    m["From"] = f"Sam GC <{frm}>"
    m["To"] = to or emailin.plus_address(ME)
    m["Subject"] = subject
    m["Message-ID"] = f"<{abs(hash((to, frm, subject)))}@made.up>"
    m.set_content(body)
    for name, data in files if files is not None else [("E set.pdf",
                                                         _plans())]:
        main, sub = ("application", "zip") if name.endswith(".zip") else \
            ("application", "pdf")
        m.add_attachment(data, maintype=main, subtype=sub, filename=name)
    return m.as_bytes()


class FakeIMAP:
    """Enough of an IMAP server to check what Email In asks for."""

    def __init__(self, mails):
        self.mails = mails              # [raw bytes]
        self.calls = []

    def __call__(self, host, port):
        self.calls.append(("connect", host, port))
        return self

    def login(self, user, pw):
        self.calls.append(("login", user))
        return "OK", [b""]

    def select(self, box, readonly=False):
        self.calls.append(("select", box, readonly))
        return "OK", [str(len(self.mails)).encode()]

    def uid(self, cmd, *args):
        self.calls.append(("uid", cmd) + tuple(str(a) for a in args))
        if cmd == "SEARCH":
            return "OK", [b" ".join(str(i + 1).encode()
                                    for i in range(len(self.mails)))]
        if cmd == "FETCH":
            raw = self.mails[int(args[0]) - 1]
            if "HEADER.FIELDS" in args[1]:
                mid = email.message_from_bytes(raw)["Message-ID"]
                return "OK", [(f"{args[0]} (RFC822.SIZE {len(raw)} BODY"
                               "[HEADER.FIELDS (MESSAGE-ID)] {40}".encode(),
                               f"Message-ID: {mid}\r\n\r\n".encode()), b")"]
            return "OK", [(b"1 (BODY[] {%d}" % len(raw), raw), b")"]
        raise AssertionError("unexpected " + cmd)

    def logout(self):
        return "BYE", [b""]


@pytest.fixture
def cfg(tmp_path, monkeypatch):
    monkeypatch.setattr(emailin, "STATE", str(tmp_path / "email_in.json"))
    return dict(emailin.DEFAULTS, on=True, host="imap.example.com",
                user=ME, address=emailin.plus_address(ME),
                senders="*@madeupbuilders.example",
                out=str(tmp_path / "out"))


def test_plus_address_host_and_senders():
    assert emailin.plus_address("jon@x.com") == "jon+takeoff@x.com"
    assert emailin.plus_address("jon+old@x.com", "plans") == \
        "jon+plans@x.com"
    assert emailin.guess_host("a@gmail.com") == "imap.gmail.com"
    c = {"user": ME, "address": emailin.plus_address(ME),
         "senders": "*@gc.example; owner@city.example"}
    assert emailin.allowed("Pat <pat.madeup+x@example.com>", c)
    assert emailin.allowed("est@gc.example", c)
    assert emailin.allowed("owner@city.example", c)
    assert not emailin.allowed("someone@else.example", c)
    assert not emailin.allowed("", c)


def test_emailed_plans_are_taken_off_and_wait_for_review(cfg):
    imap = FakeIMAP([_mail()])
    new = emailin.check_now(cfg, imap=imap, pw="app-password")
    assert len(new) == 1
    it = new[0]
    assert it["status"] == emailin.READY, it["summary"]
    assert it["added"] > 0 and "DUPLEX RECEPTACLE" in it["summary"]
    assert os.path.isfile(it["job"]) and os.path.isfile(it["xlsx"])
    assert open(os.path.join(it["folder"], "Email.txt")).read().count(
        "Need the outlets counted.") == 1
    # the mailbox was only read
    assert ("select", '"INBOX"', True) in imap.calls
    fetches = [c for c in imap.calls if c[:2] == ("uid", "FETCH")]
    assert fetches and all("PEEK" in c[3] for c in fetches)
    assert not any(c[:2] == ("uid", "STORE") for c in imap.calls)
    search = next(c for c in imap.calls if c[:2] == ("uid", "SEARCH"))
    assert "TO" in search and f'"{cfg["address"]}"' in search
    # the Excel takeoff: summary, every line with its sheet and zone, and a
    # picture of each sheet
    from openpyxl import load_workbook
    wb = load_workbook(it["xlsx"])
    assert wb.sheetnames[:2] == ["Summary", "Takeoff"]
    tk = wb["Takeoff"]
    head = [c.value for c in tk[1]]
    assert head[:6] == ["Item", "Quantity", "Unit", "Sheet", "Page", "Zone"]
    rows = list(tk.iter_rows(min_row=2, values_only=True))
    assert len(rows) == 9 and rows[0][3] == "E-101 POWER PLAN"
    assert all(r[5] for r in rows) and all(r[8] for r in rows)
    ev = wb[rows[0][8]]
    assert len(ev._images) == 1
    # a second look takes nothing twice
    assert emailin.check_now(cfg, imap=FakeIMAP([_mail()]),
                             pw="app-password") == []
    assert len(emailin.items()) == 1


def test_nothing_goes_back_before_review(cfg, monkeypatch):
    monkeypatch.setattr(mail, "OUTBOX", [])
    it = emailin.check_now(cfg, imap=FakeIMAP([_mail()]), pw="pw")[0]
    with pytest.raises(emailin.EmailInError, match="Check the takeoff"):
        emailin.send_back(it["id"])
    assert mail.OUTBOX == []
    emailin.mark_reviewed(it["id"], by="Pat")
    how = emailin.send_back(it["id"])
    assert how == "captured" and len(mail.OUTBOX) == 1
    m = mail.OUTBOX[0]
    assert m["to"] == ["gc@madeupbuilders.example"]
    assert m["subject"] == "Re: Plans for Made-Up Clinic"
    names = [os.path.basename(p) for p in m["attachments"]]
    assert any(n.endswith(" - takeoff.xlsx") for n in names)
    assert any(n.endswith(" - review copy.pdf") for n in names)
    assert emailin.item(it["id"])["status"] == emailin.SENT


def test_what_goes_back_is_the_takeoff_after_your_check(cfg, monkeypatch):
    monkeypatch.setattr(mail, "OUTBOX", [])
    it = emailin.check_now(cfg, imap=FakeIMAP([_mail()]), pw="pw")[0]
    d = fitz.open(it["job"])                 # the reviewer deletes one
    page = d[1]
    a = next(a for a in page.annots()
             if (a.info.get("subject") or "").startswith("Takeoff:"))
    page.delete_annot(a)
    d.saveIncr()
    d.close()
    emailin.mark_reviewed(it["id"])
    emailin.send_back(it["id"])
    from openpyxl import load_workbook
    rows = list(load_workbook(it["xlsx"])["Takeoff"].iter_rows(
        min_row=2, values_only=True))
    assert len(rows) == 8
    assert emailin.item(it["id"])["lines"] == 8


def test_unknown_senders_and_other_mail_are_left_alone(cfg):
    stranger = _mail(frm="who@unknown.example", subject="plans please")
    other = _mail(to=ME, subject="Lunch")             # not to the plus address
    new = emailin.check_now(cfg, imap=FakeIMAP([stranger, other]), pw="pw")
    assert len(new) == 1 and new[0]["status"] == emailin.SKIPPED
    assert not new[0]["folder"] and "who@unknown.example" in new[0]["summary"]
    assert not os.path.exists(cfg["out"])


def test_keyword_in_the_subject_without_a_plus_address(cfg):
    cfg = dict(cfg, address="", keyword="takeoff")
    hit = _mail(to=ME, subject="Takeoff: Made-Up Clinic")
    miss = _mail(to=ME, subject="Invoice")
    imap = FakeIMAP([hit, miss])
    new = emailin.check_now(cfg, imap=imap, pw="pw")
    search = next(c for c in imap.calls if c[:2] == ("uid", "SEARCH"))
    assert "SUBJECT" in search
    assert [i["subject"] for i in new] == ["Takeoff: Made-Up Clinic"]


def test_zipped_plans_and_files_that_are_not_pdfs(cfg):
    z = io.BytesIO()
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("set/E-sheets.pdf", _plans())
        zf.writestr("readme.txt", "hi")
    raw = _mail(files=[("plans.zip", z.getvalue()),
                       ("fake.pdf", b"MZ not a pdf"),
                       ("run.exe", b"MZ")])
    it = emailin.check_now(cfg, imap=FakeIMAP([raw]), pw="pw")[0]
    assert it["status"] == emailin.READY, it["summary"]
    assert it["files"] == ["E-sheets.pdf"]


def test_an_email_with_no_pdf(cfg):
    it = emailin.check_now(cfg, imap=FakeIMAP([_mail(files=[])]),
                           pw="pw")[0]
    assert it["status"] == emailin.FAILED
    assert "no PDF" in it["summary"]


def test_folder_route(cfg, tmp_path):
    box = tmp_path / "saved mail"
    box.mkdir()
    (box / "plans.eml").write_bytes(_mail())
    (box / "bare.pdf").write_bytes(_plans())
    old = 1_000_000_000
    for p in box.iterdir():
        os.utime(p, (old, old))
    cfg = dict(cfg, how="folder", folder=str(box))
    new = emailin.check_now(cfg)
    assert sorted(i["status"] for i in new) == [emailin.READY] * 2
    assert emailin.check_now(cfg) == []
    assert sorted(os.listdir(box)) == ["bare.pdf", "plans.eml"]


def test_setup_needed_messages(cfg):
    with pytest.raises(emailin.EmailInError, match="password"):
        emailin.fetch_imap(dict(cfg), set(), FakeIMAP([]), pw="")
    with pytest.raises(emailin.EmailInError, match="Set up"):
        emailin.fetch_imap(dict(cfg, host="", user=""), set(),
                           FakeIMAP([]), pw="x")
    with pytest.raises(emailin.EmailInError, match="folder"):
        emailin.fetch_folder(dict(cfg, how="folder", folder=""), set())


# ---- desktop: File > Email Plans In --------------------------------------------

from test_gui import ANSWERS, win, qapp                    # noqa: E402,F401


def test_desktop_check_review_and_send(win, cfg, monkeypatch):
    from app import emailin_ui
    monkeypatch.setattr(mail, "OUTBOX", [])
    monkeypatch.setattr(emailin, "config", lambda: dict(cfg))
    imap = FakeIMAP([_mail()])
    real = emailin.check_now
    monkeypatch.setattr(emailin, "check_now",
                        lambda c=None, **k: real(c, imap=imap, pw="pw"))
    acts = [a.text() for a in win.findChildren(
        type(win.menuBar().actions()[0]))]
    assert "Emailed Plans (check and send back)…" in acts
    st = emailin_ui.check(win, quiet=False, wait=True)
    assert len(st["new"]) == 1
    dlg = emailin_ui.show(win, show_it=False)
    assert dlg.table.rowCount() == 1
    assert dlg.table.item(0, 3).text() == emailin.READY
    assert not dlg.b_send.isEnabled() and dlg.b_rev.isEnabled()
    dlg.open_job()
    assert win._path == st["new"][0]["job"]
    assert dlg.reviewed(ask=False)
    assert dlg.b_send.isEnabled()
    assert dlg.send(review_copy=True) == "captured"
    assert dlg.table.item(0, 3).text() == emailin.SENT
    assert len(mail.OUTBOX[0]["attachments"]) == 2


def test_setup_dialog_fills_in_the_server_and_plus_address(win, cfg,
                                                           monkeypatch):
    from app import emailin_ui
    saved = {}
    monkeypatch.setattr(emailin, "save_config", lambda c: saved.update(c))
    monkeypatch.setattr(emailin, "set_password",
                        lambda pw: saved.update(pw=pw))
    dlg = emailin_ui.setup(win, show_it=False)
    dlg.user.setText("jon@gmail.com")
    dlg.host.setText("")
    dlg.address.setText("")
    dlg._guess()
    assert dlg.host.text() == "imap.gmail.com"
    assert dlg.address.text() == "jon+takeoff@gmail.com"
    dlg.pw.setText("abcd efgh")
    dlg.on.setChecked(True)
    dlg.save()
    assert saved["on"] and saved["user"] == "jon@gmail.com"
    assert saved["pw"] == "abcd efgh"


# ---- follow-up questions (Dec 30) ---------------------------------------------

def _reply(body, frm="gc@madeupbuilders.example",
           subject="RE: Re: Plans for Made-Up Clinic", files=()):
    m = email.message.EmailMessage()
    m["From"] = f"Sam GC <{frm}>"
    m["To"] = ME                         # replies come to the plain address
    m["Subject"] = subject
    m["Message-ID"] = f"<{abs(hash((body, subject)))}@made.up>"
    m.set_content(body + "\n\nOn Tue, Dec 29, 2026 Pat wrote:\n> The takeoff "
                  "for the plans you sent is attached\n> 9 receptacles")
    for name, data in files:
        m.add_attachment(data, maintype="application", subtype="pdf",
                         filename=name)
    return m.as_bytes()


def _sent(cfg, monkeypatch):
    monkeypatch.setattr(mail, "OUTBOX", [])
    it = emailin.check_now(cfg, imap=FakeIMAP([_mail()]), pw="pw")[0]
    emailin.mark_reviewed(it["id"])
    emailin.send_back(it["id"])
    return it


def test_a_reply_is_a_question_answered_in_a_draft_that_waits(cfg,
                                                               monkeypatch):
    monkeypatch.setattr(emailin, "USE_AI", False)
    first = _sent(cfg, monkeypatch)
    imap = FakeIMAP([_reply("How many duplex receptacles are on E-201?")])
    new = emailin.check_now(cfg, imap=imap, pw="pw")
    # replies to the plain address are found by who the takeoff went to
    assert any(c[:2] == ("uid", "SEARCH") and "FROM" in c and
               '"gc@madeupbuilders.example"' in c for c in imap.calls)
    assert len(new) == 1
    q = new[0]
    assert q["kind"] == "question" and q["parent"] == first["id"]
    assert q["status"] == emailin.READY
    assert q["question"] == "How many duplex receptacles are on E-201?"
    assert "DUPLEX RECEPTACLE: 9 ea" in q["draft"]
    assert "E-201 POWER PLAN 3" in q["draft"] and q["found"]
    # nothing went: only the takeoff from before is in the outbox
    assert len(mail.OUTBOX) == 1
    with pytest.raises(emailin.EmailInError, match="approve it first"):
        emailin.send_back(q["id"])
    with pytest.raises(emailin.EmailInError, match="Approve and Send"):
        emailin.mark_reviewed(q["id"])
    emailin.approve_answer(q["id"], q["draft"] + "\nCall me if not.")
    assert emailin.send_back(q["id"]) == "captured"
    m = mail.OUTBOX[-1]
    assert m["to"] == ["gc@madeupbuilders.example"]
    assert m["subject"] == "RE: Re: Plans for Made-Up Clinic"
    assert m["body"].endswith("Call me if not.") and not m["attachments"]
    assert emailin.item(q["id"])["status"] == emailin.SENT


def test_a_question_nothing_answers_says_so(cfg, monkeypatch):
    monkeypatch.setattr(emailin, "USE_AI", False)
    _sent(cfg, monkeypatch)
    q = emailin.check_now(cfg, imap=FakeIMAP([_reply(
        "What is the roofing warranty?")]), pw="pw")[0]
    assert q["kind"] == "question" and not q["found"]
    assert "couldn't find that" in q["draft"]


def test_the_local_ai_words_it_from_the_takeoff(cfg, monkeypatch):
    first = _sent(cfg, monkeypatch)
    seen = {}

    def ask(prompt):
        seen["prompt"] = prompt
        return "There are 9 duplex receptacles [1]."
    d = emailin.draft_answer(first["job"], "How many outlets in total?",
                             first.get("sheets") or
                             emailin.item(first["id"])["sheets"], ask=ask,
                             use_ai=True)
    assert "9" in d["text"] and "DUPLEX RECEPTACLE" in seen.get(
        "prompt", "DUPLEX RECEPTACLE")


def test_other_mail_from_that_person_and_new_plans_in_a_reply(cfg,
                                                               monkeypatch):
    monkeypatch.setattr(emailin, "USE_AI", False)
    _sent(cfg, monkeypatch)
    lunch = _reply("Lunch Friday?", subject="Lunch")
    revised = _reply("Revised set attached.", files=[("E rev 2.pdf",
                                                      _plans())])
    new = emailin.check_now(cfg, imap=FakeIMAP([lunch, revised]), pw="pw")
    assert len(new) == 1
    assert new[0].get("kind") != "question"
    assert new[0]["status"] == emailin.READY and new[0]["added"] > 0


def test_question_text_leaves_the_quoted_email_out():
    assert emailin.question_text("Is the base bid?\n\nOn Mon, Pat wrote:\n> "
                                 "old") == "Is the base bid?"
    assert emailin.question_text("Q?\n-----Original Message-----\nx") == "Q?"
    assert emailin.norm_subject("RE: Fwd: re:  Plans  A") == "plans a"


def test_desktop_answer_a_question(win, cfg, monkeypatch):
    from app import emailin_ui
    monkeypatch.setattr(emailin, "USE_AI", False)
    _sent(cfg, monkeypatch)
    emailin.check_now(cfg, imap=FakeIMAP([_reply(
        "How many duplex receptacles on E-201?")]), pw="pw")
    dlg = emailin_ui.show(win, show_it=False)
    assert dlg.table.item(0, 2).text().startswith("Question: How many")
    assert dlg.b_ans.isEnabled() and not dlg.b_send.isEnabled() and \
        not dlg.b_rev.isEnabled()
    ans = dlg.answer(show_it=False)
    assert "DUPLEX RECEPTACLE: 9 ea" in ans.text.toPlainText()
    ans.text.setPlainText("Three on E-201.")
    ans.send()
    assert ans.how == "captured"
    assert mail.OUTBOX[-1]["body"] == "Three on E-201."
