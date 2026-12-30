"""Main-window commands for the client proposal: Create Proposal and the
signature packet after it (PR 253, Dec 23). Moved out of main_window.py so
it stays under its size limit (tests/test_main_window_split_nov25.py);
MainWindow inherits ProposalMixin and every method works as before.
"""
import os

from PySide6.QtWidgets import QMessageBox

from .main_window import log, UNLOCKED_BID_WARNING


class ProposalMixin:
    def create_proposal(self, data=None, comp=None, note="", packet=False):
        """Build a client proposal PDF from the assembly estimate and open
        it in a new tab (a priced bid). Returns the new document. `note` is
        shown at the top of the dialog; `packet`: go on to a signature
        packet (the dialog's Create Signature Packet does)."""
        from . import proposal
        v = self._view
        if not v:
            return None
        if data is None:
            from . import prebid
            warning = None
            if not prebid.lock_state(v.doc):
                # shown inside the proposal dialog rather than as a modal
                # box of its own first (review 0.12.35 #20)
                warning = UNLOCKED_BID_WARNING
                self._flash(warning, 10000)
            from .estimating import bidgate_ui
            gate = bidgate_ui.gate_text(v.doc)    # Addenda Gate (Nov 3)
            if gate:
                warning = (warning + "\n\n" if warning else "") + gate
            warning = "\n\n".join(filter(None, [note, warning])) or None
            from .proposal_ui import ProposalDialog
            dlg = ProposalDialog(v.doc, self, warning=warning)
            if not dlg.exec():
                return None
            data, comp = dlg.result_data, dlg.company_values()
            packet = dlg.packet
            proposal.save_company(comp)
        comp = comp if comp is not None else proposal.company()
        try:
            out, spots = proposal.make_packet(v.doc, data, comp)
        except Exception as ex:
            log.exception("proposal")
            QMessageBox.warning(self, "Proposal",
                                f"Could not create the proposal:\n{ex}")
            return None
        proposal.write(v.doc, data)          # remembered with the job
        from . import revisions       # the bid as it went out (Dec 29)
        revisions.pin_proposal(v.doc, data)
        self._doc_edited()
        src = self._path
        self.open_document(out, f"Proposal {data.get('number', '')}")
        if self._tab is not None:            # Save As default: company rule
            from .reportname import report_file_name
            name = report_file_name("Proposal", data.get("project") or "",
                                    data.get("number") or None,
                                    data.get("date"))
            self._tab.suggest = os.path.join(os.path.dirname(src), name) \
                if src else name
        if packet:
            self.open_signature_packet(spots, data, comp)
        else:
            self._flash("Proposal created - use File > Save As to keep it")
        return out

    def open_signature_packet(self, spots, data, comp):
        """The proposal just opened, boxed, saved and ready to send."""
        from .esign_ui import open_packet
        return open_packet(self, spots, data, comp)

