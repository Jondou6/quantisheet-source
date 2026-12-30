"""The main window's Regional Cost Database, Excel Live Sync and Sync
Folder commands (Dec 12, closing the Dec 12 comparison gaps), kept out of
main_window.py, which has a size limit."""
import logging

log = logging.getLogger(__name__)


class SyncMixin:
    def regional_cost_database(self, search=""):
        """Estimate > Regional Cost Database: every state and 365 metro
        areas, their factors and labor rates; Check for Update."""
        from .regionaldb_ui import RegionalCostDialog
        v = getattr(self, "_view", None)
        dlg = RegionalCostDialog(self, v.doc if v else None, search)
        self._regional_dlg = dlg
        dlg.exec()
        return dlg

    def excel_live_sync(self, show=True):
        """Estimate > Excel Live Sync: the job and your own bid workbook
        kept in step both ways."""
        from .xlsync_ui import ExcelSyncDialog
        v = getattr(self, "_view", None)
        if v is None:
            return None
        dlg = ExcelSyncDialog(self, v.doc)
        self._xlsync_dlg = dlg
        if show:
            dlg.exec()
            try:
                self.estimate.refresh()
            except Exception:                             # noqa: BLE001
                pass
        return dlg

    def sync_folder(self, show=True):
        """File > Copies & Cloud > Sync Folder: Bid Board, cost edits and
        jobs shared through OneDrive / Dropbox / Google Drive / a share."""
        from .syncfolder_ui import SyncFolderDialog
        dlg = SyncFolderDialog(self)
        self._syncfolder_dlg = dlg
        if show:
            dlg.exec()
        return dlg

    def _start_live_sync(self):
        """The two watchers: Excel Live Sync (only does anything for a job
        linked to a workbook) and the Sync Folder (only when one is
        chosen)."""
        try:
            from . import xlsync_ui
            xlsync_ui.start(self)
        except Exception:                                 # noqa: BLE001
            log.debug("Excel Live Sync not watching", exc_info=True)
        try:
            from . import syncfolder, syncfolder_ui
            if syncfolder.folder():
                syncfolder_ui.start(self)
        except Exception:                                 # noqa: BLE001
            log.debug("Sync Folder not watching", exc_info=True)
