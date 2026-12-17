"""Pictures of Team Chat on a made-up job (Riverbend Branch Library): the
Team Chat window (channels, Who's Who, workflow) in the light and the dark
theme, and the cards the made-up updates make, drawn the way each chat
shows them (a picture of the card's content, not a chat program).

    python tools/chat_shots.py OUT_DIR

Nothing is sent: the chats are faked (urlopen replaced).
"""
import io
import json
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if os.path.isdir(r"C:\Windows\Fonts"):
    os.environ.setdefault("QT_QPA_FONTDIR", r"C:\Windows\Fonts")

from PySide6.QtWidgets import QApplication, QMessageBox     # noqa: E402

from app import chatpost, extnames, secretstore, settings, theme  # noqa: E402

TMP = tempfile.mkdtemp(prefix="quantisheet-chat-")
settings.DIR = os.path.join(TMP, "cfg")
settings.PATH = os.path.join(settings.DIR, "settings.json")
settings._cache = {"author": "Pat Morgan"}
QMessageBox.information = staticmethod(lambda *a, **k: 0)
_VAULT = {}
secretstore.set_secret = lambda k, v: _VAULT.__setitem__(k, v)
secretstore.get_secret = lambda k: _VAULT.get(k, "")
SENT = []


class _Resp(io.BytesIO):
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def _fake(req, timeout=None):
    SENT.append((req.full_url, json.loads(req.data)))
    return _Resp(b"ok")


chatpost._urlopen = _fake
chatpost._background = lambda fn: fn()


def made_up_job():
    from app.pm.store import ProjectStore
    st = ProjectStore(os.path.join(TMP, "Riverbend Branch Library"))
    st.data["name"] = "Riverbend Branch Library"
    chatpost.add_channel(
        "#job-104-riverbend",
        f"https://{extnames.CHAT_A_HOST}{extnames.CHAT_A_PATH}"
        "T000/B000/madeupmadeup",
        jobs=["Riverbend Branch Library"], mention="",
        events=chatpost.DEFAULT_EVENTS + ["punch_new"])
    chatpost.add_channel(
        "Estimating (Chat B)",
        f"https://prod-12.westus{extnames.CHAT_B_HOST_ENDS[0]}:443/"
        "workflows/madeup/"
        "triggers/manual/paths/invoke",
        events=["bid_result", "bid_due", "addendum"])
    chatpost.add_channel(
        "Field updates (Chat C)",
        f"https://{extnames.CHAT_C_HOST}{extnames.CHAT_C_PATH}"
        "AAAAmadeup/messages?key=k",
        events=["daily", "punch_ready", "digest"])
    c = chatpost.config()
    c["people"] = {"Ann Arch": {"chat_a": "U0ANNARCH", "chat_c": "",
                                "chat_b": "ann@arch.example"},
                   "Sam Sub": {"chat_a": "U0SAMSUB", "chat_c": "users/1029",
                               "chat_b": ""}}
    chatpost.save_config(c)
    r = st.save_record("rfi", {"subject": "Footing depth at grid C-4",
                               "question": "S-101 shows F3 at 3'-0\" below "
                                           "grade; detail 4/S-501 shows "
                                           "4'-0\". Which governs?",
                               "to": "Ann Arch", "due": "2026-12-18",
                               "drawing": "S-101", "status": "Open"})
    st.save_record("rfi", dict(r, answer="Use 4'-0\" per 4/S-501.",
                               cost_impact="Yes", cost_amount=2400,
                               schedule_days=1))
    st.save_record("punch", {"title": "Touch up paint at stair 2",
                             "location": "Stair 2, level 2",
                             "assignee": "Sam Sub", "due": "2026-12-19",
                             "status": "Work Required"})
    return st


def main(argv):
    out = argv[0] if argv else os.path.join(ROOT, ".run", "chat")
    os.makedirs(out, exist_ok=True)
    app = QApplication.instance() or QApplication([])
    made_up_job()
    from app import chatpost_ui
    for mode in ("light", "dark"):
        theme.apply(app, mode)
        d = chatpost_ui.TeamChatDialog()
        d.resize(1100, 720)
        d.show()
        d.list.setCurrentRow(0)
        for tab in range(3):
            d.tabs.setCurrentIndex(tab)
            for _ in range(4):
                app.processEvents()
            p = os.path.join(out, f"window-{['channels', 'people', 'workflow'][tab]}-{mode}.png")
            d.grab().save(p)
            print("saved", p, flush=True)
        d.close()
    with open(os.path.join(out, "sent.json"), "w", encoding="utf-8") as f:
        json.dump(SENT, f, indent=1, ensure_ascii=False)
    print(len(SENT), "made-up posts in sent.json")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
