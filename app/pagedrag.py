"""Dragging page thumbnails into a new order (Nov 30, Jon: "The drag and
drop feature is not working trying to move pdf pages when trying to
organize them").

Both page lists - the Pages panel beside the drawing and the Organize
Pages window - were Qt icon views set to let items "snap" where they are
dropped. In that mode Qt moves the picture to the spot on screen but
leaves the order of the pages as it was, so nothing moved. Here the lists
take a drag of their own pages themselves: the selected pages go before
the page under the pointer (or after it, past its middle), and the list
says which pages moved where.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractItemView, QListView


def setup(view):
    """Icon view whose drags reorder: items never float to a free spot,
    dragging stays on, and a line shows where the pages will go."""
    view.setMovement(QListView.Static)      # (this also turns drag off)
    view.setDragEnabled(True)
    view.setAcceptDrops(True)
    view.viewport().setAcceptDrops(True)
    view.setDropIndicatorShown(True)
    view.setDragDropMode(QAbstractItemView.DragDrop)
    view.setDefaultDropAction(Qt.MoveAction)


def target_row(view, pos):
    """The row the dropped pages go before (count = at the end). In a
    grid that runs left to right the halves are left and right; in a
    single column, top and bottom."""
    idx = view.indexAt(pos)
    if not idx.isValid():
        # past the last page, or in a gap: the nearest row before `pos`
        best = view.count()
        for r in range(view.count()):
            rect = view.visualItemRect(view.item(r))
            if rect.top() > pos.y() or (rect.bottom() >= pos.y() and
                                        rect.left() > pos.x()):
                best = r
                break
        return best
    r = view.visualItemRect(view.item(idx.row()))
    across = view.flow() == QListView.LeftToRight and view.isWrapping()
    after = pos.x() > r.center().x() if across else pos.y() > r.center().y()
    return idx.row() + (1 if after else 0)


def new_order(count, rows, to):
    """The order after moving `rows` (kept in their order) to before row
    `to`: a list of old row numbers."""
    rows = sorted(set(r for r in rows if 0 <= r < count))
    rest = [r for r in range(count) if r not in rows]
    at = sum(1 for r in rest if r < to)
    return rest[:at] + rows + rest[at:]


def start_drag(view):
    """Start dragging the selected pages. Done here, not by Qt: after a
    "move" drop Qt deletes the dragged items itself unless its own drop
    code ran - and the drop is handled here - so the pages would vanish
    from the list. This drag never removes anything; the drop reorders."""
    from PySide6.QtGui import QDrag
    items = view.selectedItems()
    if not items:
        return
    md = view.mimeData(items)
    if md is None:
        return
    drag = QDrag(view)
    drag.setMimeData(md)
    icon = items[0].icon()
    if not icon.isNull():
        size = view.iconSize()
        drag.setPixmap(icon.pixmap(size.width() // 2, size.height() // 2))
    view._dragging = True
    try:
        drag.exec(Qt.CopyAction | Qt.MoveAction, Qt.MoveAction)
    finally:
        view._dragging = False


def is_own_drag(view, event):
    """A drag of this list's own items (not files from outside)."""
    try:
        if event.source() is view:
            return True
    except RuntimeError:
        pass
    md = event.mimeData()
    return (md.hasFormat("application/x-qabstractitemmodeldatalist")
            and getattr(view, "_dragging", False))
