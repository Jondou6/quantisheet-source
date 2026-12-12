"""A Bluebeam .btx file double-clicked or dropped on the window lands in
the Tool Chest as a set (plan item 18.1)."""
import os

import pytest

fitz = pytest.importorskip("fitz")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from test_btx import AREA, COUNT, _file, _item  # noqa: E402
from test_gui import ANSWERS, win, qapp  # noqa: E402,F401


def test_window_opens_a_btx_into_the_tool_chest(win, tmp_path):
    path = _file(tmp_path, "Bluebeam Takeoff", [
        _item("AnnotationMeasureArea", AREA),
        _item("AnnotationMeasureCount", COUNT)])
    win.chest.chest.pop("Bluebeam Takeoff", None)
    assert win.open_path(path)
    tools = win.chest.chest["Bluebeam Takeoff"]
    assert [t["tool"] for t in tools] == ["measure_area", "count"]
    # opening it again replaces the set instead of doubling it
    assert win.open_path(path)
    assert len(win.chest.chest["Bluebeam Takeoff"]) == 2
    win.chest.chest.pop("Bluebeam Takeoff", None)
