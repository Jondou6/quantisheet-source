"""The Procore file link's two commands (procore_link): Takeoff > Export
Budget to Procore, and Project Center > Import RFIs / Submittals from
Procore."""
import os

from PySide6.QtWidgets import QFileDialog, QMessageBox

from . import procore_link as pl
from .dmoney import c2 as _c2

TITLE = "Procore"


def export_budget(win, path=None, template=None, ask=True):
    """The priced estimate as a Procore budget import workbook."""
    from . import assembly_codes as ac, costlayer_ui, estimate_lines
    if not getattr(win, "_view", None):
        return None
    lib = costlayer_ui.load_library(win, quiet=True) or {}
    lines, unbound = ac.priced_lines(win._view.doc, lib)
    lines = list(lines) + estimate_lines.sage_lines(win._view.doc)
    rows, problems = pl.budget_rows(lines)
    if not rows:
        QMessageBox.information(
            win, TITLE, "Nothing to export: the estimate has no priced "
            "lines with a cost code yet.")
        return None
    if ask:
        s = pl.budget_summary(rows, problems)
        box = QMessageBox(win)
        box.setWindowTitle("Export Budget to Procore")
        box.setText(f"{s['lines']} budget line(s), ${_c2(s['total']):,.2f}."
                    + (f" {s['left_out']} line(s) will be left out (no "
                       "cost code or cost type)." if s["left_out"] else ""))
        box.setInformativeText(
            "Procore reads its own Excel template. In your Procore "
            "project open Budget > Import, download the template, then "
            "pick it here and it is filled in. The cost codes must match "
            "the project's cost codes in Procore."
            + (f"\n\nProcore takes 500 lines an import, so {s['files']} "
               "files will be written." if s["files"] > 1 else ""))
        b_t = box.addButton("Pick Procore Template…", QMessageBox.AcceptRole)
        b_p = box.addButton("Plain Workbook", QMessageBox.ActionRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        hit = box.clickedButton()
        if hit is b_t:
            template, _ = QFileDialog.getOpenFileName(
                win, "Procore budget import template", "",
                "Excel workbook (*.xlsx)")
            if not template:
                return None
        elif hit is not b_p:
            return None
    if not path:
        path, _ = QFileDialog.getSaveFileName(
            win, "Export Budget to Procore", "procore-budget.xlsx",
            "Excel workbook (*.xlsx)")
        if not path:
            return None
    try:
        out = pl.write_budget(path, rows, template=template)
    except (OSError, ValueError) as e:
        QMessageBox.warning(win, TITLE, str(e))
        return None
    msg = (f"{len(rows)} budget line(s) written to "
           + ", ".join(os.path.basename(p) for p in out) + ".\n\nIn "
           "Procore: Budget > Import, and choose the file.")
    if problems or unbound:
        left = [f"line {p['line']}: {p['description']} - {p['reason']}"
                for p in problems[:12]]
        if unbound:
            left.append(f"{len(unbound)} takeoff group(s) not bound to an "
                        "assembly")
        msg += "\n\nLeft out:\n" + "\n".join(left)
    QMessageBox.information(win, TITLE, msg)
    return out


def import_log(center, kind="rfi", path=None):
    """A Procore RFI or Submittal list export into the Project Center."""
    word = "RFI" if kind == "rfi" else "Submittal"
    if not path:
        path, _ = QFileDialog.getOpenFileName(
            center, f"{word} list exported from Procore", "",
            "Procore export (*.csv *.xlsx);;All files (*)")
        if not path:
            return None
    try:
        recs, notes = pl.read_log(path, kind)
        added, updated = pl.import_log(center.store, recs, kind)
    except (OSError, ValueError) as e:
        QMessageBox.warning(center, TITLE, str(e))
        return None
    msg = (f"{added} {word}(s) added and {updated} updated from "
           f"{os.path.basename(path)}.")
    if notes:
        msg += "\n\n" + "\n".join(notes[:12])
    QMessageBox.information(center, TITLE, msg)
    try:
        center.home_dirty = True
        center.show_tool(kind)
    except Exception:                                     # noqa: BLE001
        pass
    return added, updated
