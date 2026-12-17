"""Dec 11 (audit): past 5000 cancelled ids the render helper forgets the
oldest, never all of them, so a render cancelled just then still isn't
run."""
from app import render_proc


class _Conn:
    def __init__(self, msgs):
        self.msgs, self.sent = list(msgs), []

    def poll(self):
        return bool(self.msgs)

    def recv(self):
        if not self.msgs:
            raise EOFError
        return self.msgs.pop(0)

    def send(self, m):
        self.sent.append(m)


def test_a_recent_cancel_survives_a_flood(tmp_path):
    p = str(tmp_path / "none.pdf")
    conn = _Conn([("cancel", list(range(1, 6001))),
                  ("release", 5999, p),         # cancelled lately: skipped
                  ("release", 7000, p),         # never cancelled: answered
                  ("stop",)])
    render_proc._serve(conn)
    assert [m[1] for m in conn.sent] == [7000]
