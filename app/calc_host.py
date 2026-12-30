"""QuantiSheet as the host of the shared calculators (quanticalc.ui).

The calculator forms live in the quanticalc package, shared with the
standalone QuantiCalc app. What only QuantiSheet has - its theme, the open
drawing's takeoff, roof-report import and the estimate - is plugged in
here, so the calculators inside QuantiSheet work exactly as before.

Imported by the app/calculators_ui (and friends) re-export modules, so it
is installed before any calculator form is built. Nothing Qt is imported
at the top: the web build installs webqt as PySide6 first."""
from quanticalc.ui import host as _host


class QuantiSheetHost(_host.Host):
    name = "QuantiSheet"
    has_drawings = True            # the More menu's PDF calculators show

    def tokens(self):
        from . import theme
        return theme.tokens()

    def widgets_added(self, root):
        # a calculator built after its window showed (Dec 29): name its
        # controls for screen readers, as a11y does when a window shows
        from . import a11y
        a11y.name_widgets(root)

    def on_theme_changed(self, fn):
        from . import theme
        theme.hub.changed.connect(fn)

    def takeoff_items(self, doc):
        if doc is None:
            return []
        from . import annotate
        return annotate.totals_items(doc)

    @property
    def roof_report(self):
        try:                       # the web build doesn't ship the reader
            from . import roof_report
        except ImportError:
            return None
        return roof_report

    def can_add_to_estimate(self, doc):
        return doc is not None

    def add_to_estimate(self, doc, rows, note):
        from . import estimate_lines as el
        return el.add(doc, [el.new_line(desc=d, qty=q, unit=u, code=c,
                                        source="Calculators", note=note)
                            for d, q, u, c in rows])


HOST = _host.install(QuantiSheetHost())
