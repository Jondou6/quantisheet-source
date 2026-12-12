"""Dec 11 (PreconSuite gap): the planroom link tracks when the invitation
was opened and which files each bidder took, on the bidder's row."""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from test_pm import _pdf, _team, env                          # noqa: E402,F401

from app import mail, settings                                # noqa: E402
from app.collab import hub as hubmod                          # noqa: E402
from app.pm import actions, bidreports                        # noqa: E402
from app.pm.store import ProjectStore                         # noqa: E402


def _sent_package(tmp):
    s = ProjectStore(str(tmp / "p"))
    _team(s)
    s.connect("ws://hub", "Planroom Job", "pw123456")
    a = s.attach(str(_pdf(tmp / "E-101.pdf")))
    b = s.attach(str(_pdf(tmp / "Addendum 1.pdf")))
    pkg = s.save_record("bidpkg", {
        "title": "Electrical", "trades": "26 00 00", "due": "2026-12-20",
        "documents": [a, b],
        "bidders": [{"company": "Volt Electric",
                     "email": "bids@volt.example"},
                    {"company": "Spark Co", "email": "est@spark.example"}]})
    pkg = actions.run(actions.Ctx(s), "bidpkg", pkg, "Send Invitations")
    s.sync()
    return s, a, b


def test_invite_carries_the_open_image_and_the_hub_records_it(env):
    tmp, H = env
    s, a, b = _sent_package(tmp)
    html = mail.OUTBOX[0].get("html") or ""
    tok = s.list("bidpkg")[0]["bidders"][0]["token"]
    assert f"/hub/open/{tok}.gif" in html
    st, ctype, body = H.get(f"/hub/open/{tok}.gif")
    assert (st, ctype, body) == (200, "image/gif", hubmod.PIXEL_GIF)
    # a made-up link gets the same picture and changes nothing
    assert H.get("/hub/open/" + "x" * 24 + ".gif")[0] == 200
    s.sync()
    volt, spark = s.list("bidpkg")[0]["bidders"]
    assert volt.get("opened") and not spark.get("opened")
    assert volt["seen"].startswith("opened ") and "0 of 2 files" in \
        volt["seen"]
    # files taken from the planroom link, each once
    H.get(f"/hub/bid/{tok}/{b['sha256']}")
    H.get(f"/hub/bid/{tok}/{b['sha256']}")
    s.sync()
    volt = s.list("bidpkg")[0]["bidders"][0]
    assert [d["name"] for d in volt["downloads"]] == ["Addendum 1.pdf"]
    assert "1 of 2 files" in volt["seen"]
    cov = bidreports.coverage_rows(s)
    head, row = cov[0], cov[1]
    assert row[head.index("Files taken")] == "Addendum 1.pdf"
    assert row[head.index("Opened")]


def test_open_tracking_can_be_turned_off(env):
    tmp, H = env
    settings.set("bid_track_opens", False)
    _sent_package(tmp)
    assert "/hub/open/" not in (mail.OUTBOX[0].get("html") or "")
