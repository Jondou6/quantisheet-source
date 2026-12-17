"""File > Copies & Cloud > Sync Folder... (Dec 12): pick the folder your
devices already share (OneDrive, Dropbox, Google Drive, iCloud Drive or a
network share), see who syncs there, sync now, open the jobs in it, and
look at anything two devices changed at once. The engine is
syncfolder.py; start() syncs on its own while QuantiSheet is open."""
import logging
import os

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog,
                               QDialogButtonBox, QFileDialog, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton,
                               QTabWidget, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from . import settings, syncfolder

log = logging.getLogger(__name__)
AUTO = "sync_folder_auto"
EVERY_MS = 90_000


def _cell(t):
    it = QTableWidgetItem(str(t))
    try:
        from PySide6.QtCore import Qt
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    except Exception:                                     # noqa: BLE001
        pass
    return it


def summary(r):
    """One plain line about a sync's result."""
    ch = r.get("changed") or {}
    bits = []
    if ch.get("bidboard"):
        bits.append(f"{ch['bidboard']} bid(s) updated")
    if ch.get("locations"):
        bits.append(f"{ch['locations']} cost factor(s) updated")
    if r.get("conflicts"):
        bits.append(f"{len(r['conflicts'])} change(s) made on two devices "
                    "at once (see Conflicts; nothing was lost)")
    if r.get("copies"):
        bits.append(f"{len(r['copies'])} job copy(ies) a cloud service "
                    "made when two devices saved at once (see Jobs)")
    return (f"Synced with {r.get('devices', 1)} device(s) at "
            f"{str(r.get('at', ''))[11:16]}: " +
            (", ".join(bits) if bits else "everything was already the "
             "same") + ".")


class SyncFolderDialog(QDialog):
    def __init__(self, win=None):
        super().__init__(win if isinstance(win, QWidget) else None)
        self.win = win
        self.setWindowTitle("Sync Folder")
        self.resize(900, 600)
        lay = QVBoxLayout(self)
        intro = QLabel(
            "Share the Bid Board, your cost edits and job PDFs between your "
            "PCs, Macs, phones and tablets through a folder you already "
            "sync - OneDrive, Dropbox, Google Drive, iCloud Drive or a "
            "network share. No QuantiSheet server or account: the folder's "
            "own service carries the files. Each device writes only its own "
            "file there, so two devices never save over each other.")
        intro.setWordWrap(True)
        lay.addWidget(intro)
        row = QHBoxLayout()
        row.addWidget(QLabel("Folder:"))
        self.pick = QComboBox()
        self.pick.setEditable(False)
        self.found = syncfolder.suggest_folders()
        self.pick.addItem("(choose)", "")
        for lab, p in self.found:
            self.pick.addItem(f"{lab}: {p}", p)
        cur = syncfolder.folder()
        if cur and self.pick.findData(cur) < 0:
            self.pick.addItem(cur, cur)
        if cur:
            self.pick.setCurrentIndex(self.pick.findData(cur))
        row.addWidget(self.pick, 1)
        b = QPushButton("Browse...")
        b.clicked.connect(lambda: self.browse())
        row.addWidget(b)
        self.use_btn = QPushButton("Use This Folder")
        self.use_btn.clicked.connect(lambda: self.use_folder())
        row.addWidget(self.use_btn)
        lay.addLayout(row)
        row = QHBoxLayout()
        row.addWidget(QLabel("This device's name:"))
        self.name = QLineEdit(syncfolder.device_name())
        self.name.editingFinished.connect(
            lambda: settings.set(syncfolder.NAME_KEY,
                                 self.name.text().strip()))
        row.addWidget(self.name, 1)
        self.sync_btn = QPushButton("Sync Now")
        self.sync_btn.clicked.connect(lambda: self.sync())
        row.addWidget(self.sync_btn)
        self.off_btn = QPushButton("Stop Syncing")
        self.off_btn.clicked.connect(lambda: self.stop())
        row.addWidget(self.off_btn)
        lay.addLayout(row)
        self.auto = QCheckBox("Sync on its own: when QuantiSheet starts, "
                              "and every minute and a half while it's "
                              "open")
        self.auto.setChecked(bool(settings.get(AUTO, True)))
        self.auto.toggled.connect(lambda on: settings.set(AUTO, bool(on)))
        lay.addWidget(self.auto)
        self.status = QLabel("")
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        # devices
        w = QWidget()
        v = QVBoxLayout(w)
        self.devs = QTableWidget(0, 3)
        self.devs.setHorizontalHeaderLabels(["Device", "Last synced",
                                             "Bids"])
        self.devs.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        v.addWidget(self.devs)
        self.tabs.addTab(w, "Devices")
        # jobs
        w = QWidget()
        v = QVBoxLayout(w)
        self.jobs = QTableWidget(0, 3)
        self.jobs.setHorizontalHeaderLabels(["Job", "Saved", "Note"])
        self.jobs.horizontalHeader().setSectionResizeMode(
            0, QHeaderView.Stretch)
        v.addWidget(self.jobs)
        row = QHBoxLayout()
        b = QPushButton("Open")
        b.clicked.connect(lambda: self.open_job())
        row.addWidget(b)
        self.add_btn = QPushButton("Put This Job in the Folder")
        self.add_btn.clicked.connect(lambda: self.add_job())
        row.addWidget(self.add_btn)
        row.addStretch(1)
        v.addLayout(row)
        self.tabs.addTab(w, "Jobs")
        # conflicts
        w = QWidget()
        v = QVBoxLayout(w)
        v.addWidget(QLabel("When two devices changed the same thing before "
                           "syncing, the later change was kept and the "
                           "other is here. Put Back makes it the newest."))
        self.conf = QTableWidget(0, 2)
        self.conf.setHorizontalHeaderLabels(["When", "What"])
        self.conf.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.Stretch)
        v.addWidget(self.conf)
        row = QHBoxLayout()
        b = QPushButton("Put Back the Other Value")
        b.clicked.connect(lambda: self.put_back())
        row.addWidget(b)
        b = QPushButton("Dismiss")
        b.clicked.connect(lambda: self.dismiss())
        row.addWidget(b)
        row.addStretch(1)
        v.addLayout(row)
        self.tabs.addTab(w, "Conflicts")
        bb = QDialogButtonBox()
        bb.addButton(QDialogButtonBox.Close).clicked.connect(self.reject)
        lay.addWidget(bb)
        self.refresh()

    # ---- showing ---------------------------------------------------------------
    def refresh(self):
        st = syncfolder.status()
        on = bool(st["folder"])
        self.sync_btn.setEnabled(on)
        self.off_btn.setEnabled(on)
        self.add_btn.setEnabled(on and self._doc() is not None)
        if not on:
            self.status.setText("Not syncing. Pick a folder you already "
                                "share between your devices, then Use This "
                                "Folder.")
        elif not st["reachable"]:
            self.status.setText(f"The sync folder can't be reached right "
                                f"now: {st['root']}. Your data stays on "
                                "this device and syncs when it's back.")
        elif not self.status.text():
            self.status.setText(
                f"Syncing through {st['root']}" + (
                    f", last {st['synced'][:16].replace('T', ' ')}."
                    if st["synced"] else "."))
        self.devs.setRowCount(len(st["devices"]))
        for i, d in enumerate(st["devices"]):
            me = " (this device)" if d["device"] == st["device"] else ""
            self.devs.setItem(i, 0, _cell((d["name"] or d["device"]) + me))
            self.devs.setItem(i, 1, _cell(str(d["updated"])[:16].replace(
                "T", " ")))
            self.devs.setItem(i, 2, _cell(d["bids"]))
        self.job_rows = syncfolder.jobs() if on and st["reachable"] else []
        self.jobs.setRowCount(len(self.job_rows))
        for i, j in enumerate(self.job_rows):
            self.jobs.setItem(i, 0, _cell(j["name"]))
            self.jobs.setItem(i, 1, _cell(j["modified"]))
            self.jobs.setItem(i, 2, _cell(
                f"Copy of {j['copy_of']} made when two devices saved at "
                "once: open both and keep what you need" if j["copy_of"]
                else ""))
        self.conf_rows = list(reversed(syncfolder.conflicts()))
        self.conf.setRowCount(len(self.conf_rows))
        for i, c in enumerate(self.conf_rows):
            self.conf.setItem(i, 0, _cell(str(c.get("seen", ""))[:16]
                                          .replace("T", " ")))
            self.conf.setItem(i, 1, _cell(syncfolder.describe_conflict(c)))
        self.tabs.setTabText(2, f"Conflicts ({len(self.conf_rows)})"
                             if self.conf_rows else "Conflicts")
        return st

    def _doc(self):
        v = getattr(self.win, "_view", None)
        return getattr(v, "doc", None)

    # ---- actions ---------------------------------------------------------------
    def browse(self, path=None):
        if not path:
            path = QFileDialog.getExistingDirectory(
                self, "The folder your devices share")
        if not path:
            return None
        if self.pick.findData(path) < 0:
            self.pick.addItem(path, path)
        self.pick.setCurrentIndex(self.pick.findData(path))
        return self.use_folder()

    def use_folder(self):
        p = self.pick.currentData()
        if not p:
            self.status.setText("Choose a folder first.")
            return None
        try:
            syncfolder.set_folder(p)
        except syncfolder.SyncError as e:
            self.status.setText(str(e))
            return None
        return self.sync()

    def sync(self):
        try:
            r = syncfolder.sync()
            syncfolder.write_bundle()
        except (syncfolder.SyncError, OSError) as e:
            self.status.setText(str(e))
            self.refresh()
            return None
        self.status.setText(summary(r))
        _after(self.win, r)
        self.refresh()
        return r

    def stop(self):
        syncfolder.set_folder("")
        self.status.setText("Stopped. Everything stays on this device; the "
                            "folder keeps its files.")
        return self.refresh()

    def open_job(self, row=None):
        row = self.jobs.currentRow() if row is None else row
        if not 0 <= row < len(self.job_rows):
            return None
        p = self.job_rows[row]["path"]
        op = getattr(self.win, "open_path", None)
        if callable(op):
            op(p)
        return p

    def add_job(self):
        doc = self._doc()
        if doc is None or not getattr(doc, "name", ""):
            self.status.setText("Save the job first, then put it in the "
                                "folder.")
            return None
        try:
            dest = syncfolder.add_job(doc.name)
        except (syncfolder.SyncError, OSError) as e:
            self.status.setText(str(e))
            return None
        self.status.setText(f"Copied to {dest}. Open it from Jobs on any "
                            "device (save first if it has changes).")
        self.refresh()
        return dest

    def _conf(self):
        i = self.conf.currentRow()
        return self.conf_rows[i] if 0 <= i < len(self.conf_rows) else None

    def put_back(self):
        c = self._conf()
        if not c:
            return None
        done = syncfolder.use_other_value(c["id"])
        self.status.setText("Put back; the next sync shares it." if done
                            else "That one can't be put back (only a "
                            "changed value can).")
        _after(self.win, {"changed": {"bidboard": 1}})
        self.refresh()
        return done

    def dismiss(self):
        c = self._conf()
        if c:
            syncfolder.dismiss_conflict(c["id"])
        return self.refresh()


def _after(win, r):
    """Windows showing shared data catch up (an open Bid Board)."""
    if not (r.get("changed") or {}).get("bidboard"):
        return
    dlg = getattr(win, "_bid_board_dlg", None) or getattr(
        win, "_bidboard_dlg", None)
    for name in ("reload", "refresh", "fill"):
        fn = getattr(dlg, name, None)
        if callable(fn):
            try:
                fn()
            except Exception:                             # noqa: BLE001
                log.debug("bid board refresh", exc_info=True)
            break


# ---- syncing on its own -------------------------------------------------------------

def tick(win):
    if not settings.get(AUTO, True) or not syncfolder.folder():
        return None
    r = syncfolder.root()
    if not os.path.isdir(r):
        return None
    try:
        res = syncfolder.sync()
        syncfolder.write_bundle(r)
    except (syncfolder.SyncError, OSError) as e:
        log.info("sync folder: %s", e)
        return None
    _after(win, res)
    if res["conflicts"]:
        flash = getattr(win, "_flash", None)
        if callable(flash):
            flash(f"Sync Folder: {len(res['conflicts'])} change(s) made on "
                  "two devices at once - File > Copies & Cloud > Sync "
                  "Folder > Conflicts (nothing was lost).", 12000)
    return res


def start(win):
    t = getattr(win, "_sync_timer", None)
    if t is not None:
        return t
    t = QTimer(win)
    t.setInterval(EVERY_MS)
    t.timeout.connect(lambda: _safe_tick(win))
    t.start()
    win._sync_timer = t
    QTimer.singleShot(3000, lambda: _safe_tick(win))
    return t


def _safe_tick(win):
    try:
        return tick(win)
    except Exception:                                     # noqa: BLE001
        log.debug("sync folder tick", exc_info=True)
        return None
