"""The made-up books for tools/web_test/ask_run.js (the same pages as
tests/test_ask_direct.py): a Bid Prep packet whose bid form leaves the
contract time blank, and the fuller book that states it.

    python3 tools/web_test/ask_made_up.py OUT_DIR
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [os.path.join(ROOT, "tests"), ROOT]

import test_ask_direct as t                               # noqa: E402

out = sys.argv[1]
os.makedirs(out, exist_ok=True)
for pages, name in ((t.PACKET, t.PACKET_NAME), (t.FULL, t.FULL_NAME)):
    d = t.book(pages)
    d.save(os.path.join(out, name))
    print(os.path.join(out, name))
