"""The Assemblies panel (app/assembly_ui.py) in a window of its own, for
QuantiSheet on the web: the desktop shows it docked beside the page; the
web opens it from Estimate > More tools. Its editor and library open in
its place (app/webqt.py NeedDialog), and Take Off hands the assembly to the
page, which starts measuring with its name."""
from PySide6.QtWidgets import QDialog, QVBoxLayout

from .assembly_ui import AssembliesPanel


class AssembliesWindow(QDialog):
    def __init__(self, doc, take_off=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Assemblies")
        lay = QVBoxLayout(self)
        self.panel = AssembliesPanel()
        self.panel.current_page = 0
        lay.addWidget(self.panel)
        self.panel.set_doc(doc)
        if take_off is not None:
            self.panel.take_off.connect(take_off)
