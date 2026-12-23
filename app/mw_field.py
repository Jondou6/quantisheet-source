"""Main-window commands for the field and job tools added since 1.1.62
(Dec 10-15): punch and RFI pins on the drawing, Site Walk 360 photos,
Custom Forms, Client Selections, Earthwork From Traced Grades,
Multi-Item Takeoff, model clashes, the Civil Estimate's pages, plan files
to the team chat, Apply to Selected, Field Calculations and the job cost,
bid and portal links. Moved out of main_window.py so it stays under its
size limit (tests/test_main_window_split_nov25.py); MainWindow inherits
FieldToolsMixin and every method works as before.
"""
import os

from PySide6.QtCore import QTimer, Qt
from PySide6.QtWidgets import QDialog, QInputDialog, QMessageBox

from . import annotate, toolchest
from .main_window import log


class FieldToolsMixin:
    def apply_chest_tool(self, item):
        """Apply to Selected (Dec 11): give the markups selected
        on the page a Tool Chest tool's look and item - colour, fill, line
        width, opacity, layer, item name and Markups List values - in one
        undo step. A measurement keeps its kind and its quantity: only
        tools of the same kind (a length tool on lengths...) are applied
        to it. Returns how many markups changed."""
        v = self._view
        if not v or not v.doc:
            return 0
        refs = v.selected_refs()
        if not refs:
            self._flash("Apply to Selected: select the markups on the page "
                        "first (drag a box, or Ctrl+click), then click the "
                        "tool.")
            return 0
        marks, skipped = [], 0
        for ref in refs:
            found = annotate.find_annots(v.pg, ref)
            if not found:
                continue
            subj = (found[0].info or {}).get("subject", "")
            takeoff = subj.startswith(annotate.TAKEOFF + ":")
            kind = subj.split(":")[1] if takeoff else "plain"
            if not toolchest.fits(item, kind):
                skipped += 1
                continue
            pay = toolchest.apply_payload(item, takeoff)
            fields = toolchest.style_of(item).get("fields")
            if fields:
                pay["fields"] = fields
            if pay:
                marks.append((v.page, "set_annot", {**ref, **pay}))
        n = v.apply_marks(marks) if marks else 0
        if marks:
            self._ensure_tool_columns(item)
            self.properties.refresh()
            self.markups.refresh()
        msg = (f"Gave {len(marks)} markup{'s' if len(marks) != 1 else ''} "
               f"the look of '{item.get('name', '')}'")
        if skipped:
            msg += (f"; {skipped} left as they were (a measurement only "
                    "takes a tool of its own kind)")
        self._flash(msg + ".")
        return len(marks) if n else 0

    def custom_forms(self, show=True):
        """Project > Custom Forms (Dec 12): make your own
        forms (pour logs, toolbox talks, permits) with calculations, fill
        them in, save them as PDFs or a CSV."""
        from .fieldforms_ui import FormsWindow
        w = FormsWindow(self)
        self._forms_window = w
        if show:
            w.show()
        return w

    def client_selections(self, show=True):
        """Project > Client Selections (Dec 12): what
        the client still has to pick, each against its allowance, with
        options, pictures and the client's approval; the overages go into
        the open PDF's estimate."""
        from .selections_ui import SelectionsWindow
        v = self._view
        doc = v.doc if v is not None else None

        def added():
            self._doc_edited()
            self.estimate.refresh()
        w = SelectionsWindow(self, doc=doc, on_added=added)
        self._selections_window = w
        if show:
            w.show()
        return w

    def earthwork_grades(self, show=True):
        """Takeoff > Earthwork From Traced Grades (Dec 12): cut and fill between traced existing
        (EG) and proposed (FG) contours and spot elevations, with strip,
        subgrade, shrink and swell; the cut/fill map goes on the sheet as
        one undo step."""
        from .gradework_ui import GradeworkDialog
        v = self._view
        if v is None:
            return None

        def draw(ops, pno):
            return v.apply_marks([(pno, "add_polygon", p) for p in ops])
        dlg = GradeworkDialog(v.doc, v.page, self, draw=draw)
        if show:
            dlg.exec()
            if dlg.added:
                self._doc_edited()
                self.estimate.refresh()
        return dlg

    def new_rfi_at(self, pt):
        """Right-click > New RFI Here: an RFI on this sheet with a pin where
        you clicked (Dec 12, chief's audit). The pin is dropped when the
        RFI is OK'd (Cancel leaves the drawing alone), as one undoable
        markup; the RFI is linked to it, so Go To in the log comes back
        here and the pin shows "[RFI-004 · Open]"."""
        v = self._view
        if not v:
            return None
        from . import rfilog
        page = v.page
        sheet = rfilog.sheet_of(v.doc, page)
        pp = None
        if pt is not None:
            try:
                pp = annotate.to_page(v.pg, pt)
            except Exception:                             # noqa: BLE001
                pp = None

        def pin(vals):
            if pp is None or v.doc is None or v.doc.is_closed:
                return None
            pg = v.doc[page]
            r = pg.rect
            x = min(max(pp.x, r.x0 + 2), r.x1 - 22)
            y = min(max(pp.y, r.y0 + 2), r.y1 - 22)
            before = {annotate.tag_of(a) for a in annotate.iter_annots(pg)}
            payload = rfilog.pin_payload((x, y), rfilog.pin_text(vals))
            try:
                from . import settings
                payload["author"] = settings.author()
            except Exception:                             # noqa: BLE001
                pass
            if not v.apply_marks([(page, "add_note", payload)]):
                return None
            for a in annotate.iter_annots(v.doc[page]):
                t = annotate.tag_of(a)
                if t and t not in before:
                    return annotate.ref(a)
            return None

        self.rfi_dock.show()
        self.rfi_dock.raise_()
        since = v.history.pos
        it = self.rfis.new("RFI", {"title": "Question", "sheet": sheet,
                                   "page": page}, pin=pin)
        if it and it.get("markup"):
            try:                        # pin + RFI: one Undo takes both
                v.history.squash(since, f"New RFI Here ({it['number']})")
                self._undo_names()
            except Exception:                             # noqa: BLE001
                log.debug("undo steps not joined", exc_info=True)
            v.update()
            self._flash(f"{it['number']} pinned on {sheet}", 3000)
        return it

    # ---- field pins and Site Walk (Dec 12) -----------------
    def _drop_pin(self, page, payload):
        """Drop a note pin through the viewer (Undo and shared sessions see
        it); its ref, or None."""
        v = self._view
        before = {annotate.tag_of(a) for a in
                  annotate.iter_annots(v.doc[page])}
        if not v.apply_marks([(page, "add_note", payload)]):
            return None
        for a in annotate.iter_annots(v.doc[page]):
            t = annotate.tag_of(a)
            if t and t not in before:
                return annotate.ref(a)
        return None

    def _page_point(self, pt):
        v = self._view
        if v is None or pt is None:
            return None
        try:
            pp = annotate.to_page(v.pg, pt)
        except Exception:                                 # noqa: BLE001
            return None
        r = v.doc[v.page].rect
        return (min(max(pp.x, r.x0 + 2), r.x1 - 22),
                min(max(pp.y, r.y0 + 2), r.y1 - 22))

    def new_punch_at(self, pt, values=None, media=None):
        """Right-click > New Punch Item Here: a punch item with photos and
        voice notes, pinned where you clicked. One Undo takes back the pin
        and the item."""
        v = self._view
        if not v:
            return None
        from . import fieldpins, qa
        from .fieldpins_ui import PunchItemDialog
        page = v.page
        spot = self._page_point(pt)
        if values is None:
            dlg = PunchItemDialog(self, v.doc, None, page=page)
            if dlg.exec() != dlg.Accepted:
                return None
            values, media = dlg.values(), dlg.media()
        since = v.history.pos
        try:
            pid = qa.add_punch(v.doc, page=page, source="field pin",
                               **values)
            for ph in (media or {}).get("photos", []):
                fieldpins.attach_photo(v.doc, pid, ph["data"], ph.get("name"))
            for vn in (media or {}).get("voice", []):
                fieldpins.attach_voice(v.doc, pid, vn["data"], vn.get("mime"),
                                       vn.get("secs"), vn.get("text"))
        except (qa.QAError, fieldpins.FieldPinError) as e:
            QMessageBox.warning(self, "New Punch Item", str(e))
            return None
        p = qa.get_punch(v.doc, pid)
        if spot is not None:
            ref = self._drop_pin(page, qa.pin_payload(p, spot))
            if ref:
                qa.set_ref(v.doc, pid, page, ref)
        v.history.snapshot()
        try:                            # pin + item: one Undo takes both
            v.history.squash(since, f"New Punch Item Here ({pid})")
            self._undo_names()
        except Exception:                                 # noqa: BLE001
            log.debug("undo steps not joined", exc_info=True)
        v.mark_dirty()
        v.update()
        self._refresh_quality()
        self._flash(f"{pid} pinned on this sheet", 3000)
        return qa.get_punch(v.doc, pid)

    def _refresh_quality(self):
        dlg = getattr(self, "_quality_dlg", None)
        if dlg is not None:
            try:
                dlg.refresh()
            except Exception:                             # noqa: BLE001
                pass

    def add_360_at(self, pt, path=None, caption=None):
        """Right-click > Add 360 Photo Here: a 360 (or ordinary) photo of
        the site pinned where you clicked. Dropped on an existing 360 pin,
        it is the next walk of that spot."""
        v = self._view
        if not v:
            return None
        from . import sitewalk
        spot = self._page_point(pt)
        if spot is None:
            r = v.doc[v.page].rect
            spot = (r.x0 + r.width / 2, r.y0 + r.height / 2)
        if path is None:
            from PySide6.QtWidgets import QFileDialog
            path, _ = QFileDialog.getOpenFileName(
                self, "Add 360 Photo", "", "Photos (*.jpg *.jpeg *.png)")
            if not path:
                return None
        if caption is None:
            caption, ok = QInputDialog.getText(
                self, "Add 360 Photo", "Where is this? (optional, e.g. "
                "Level 2 corridor at grid C-4)")
            if not ok:
                return None
        page = v.page
        since = v.history.pos
        try:
            with open(path, "rb") as f:
                data = f.read()
            shot = sitewalk.add(v.doc, page, spot, data,
                                name=os.path.basename(path),
                                caption=caption, pin=False)
        except (OSError, sitewalk.SiteWalkError) as e:
            QMessageBox.warning(self, "Add 360 Photo", str(e))
            return None
        if shot["spot"] == shot["id"]:          # a new spot: its pin
            sp = next(x for x in sitewalk.spots(v.doc, page)
                      if x["spot"] == shot["id"])
            ref = self._drop_pin(page, sitewalk.pin_payload(sp))
            if ref:
                sitewalk.set_ref(v.doc, shot["id"], ref)
        v.history.snapshot()
        try:
            v.history.squash(since, f"Add 360 Photo ({shot['id']})")
            self._undo_names()
        except Exception:                                 # noqa: BLE001
            log.debug("undo steps not joined", exc_info=True)
        v.mark_dirty()
        v.update()
        what = "360 photo" if shot["is360"] else "photo"
        self._flash(f"{shot['id']}: {what} added" +
                    (f" to spot {shot['spot']}" if shot["spot"] !=
                     shot["id"] else ""), 3000)
        return shot

    def site_walk(self, spot=None):
        """Project > Site Walk (360 Photos)."""
        v = self._view
        if not v:
            return None
        from .sitewalk_ui import SiteWalkDialog
        dlg = getattr(self, "_walk_dlg", None)
        if dlg is None or dlg.doc is not v.doc:
            dlg = SiteWalkDialog(v.doc, self)
            dlg.edited.connect(self._project_edited)
            dlg.go_to.connect(self._go_rfi)
            self._walk_dlg = dlg
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        if spot:
            dlg.open_spot(spot)
        return dlg

    def field_daily(self):
        """Project > Daily Logs in This PDF (Dec 22): the daily logs
        written on a phone (web build Field > Daily Log) or here, kept
        inside the PDF; reports and Copy to Project Center."""
        v = self._view
        if not v or not v.doc:
            QMessageBox.information(
                self, "Daily Logs in This PDF", "Open the job's drawing "
                "first: the daily logs are kept inside its PDF.")
            return None
        from .fielddaily_ui import FieldDailyDialog
        dlg = getattr(self, "_daily_dlg", None)
        if dlg is None or dlg.doc is not v.doc:
            dlg = FieldDailyDialog(v.doc, self)
            dlg.edited.connect(self._project_edited)
            self._daily_dlg = dlg
        dlg.refresh()
        dlg.show()
        dlg.raise_()
        return dlg

    def merge_field_copy(self, path=None, quiet=False):
        """Project > Merge Field Work From Another Copy (Dec 22): another
        copy's punch items, daily logs, photos and voice notes into the
        open PDF, item by item, nothing overwritten (fieldmerge.py)."""
        v = self._view
        if not v or not v.doc:
            QMessageBox.information(
                self, "Merge Field Work", "Open the job's PDF first, then "
                "pick the other copy.")
            return None
        if path is None:
            from PySide6.QtWidgets import QFileDialog
            path, _ = QFileDialog.getOpenFileName(
                self, "Merge Field Work From Another Copy",
                os.path.dirname(self._path or ""), "PDF (*.pdf)")
            if not path:
                return None
        import fitz
        from . import fieldmerge
        try:
            other = fitz.open(path)
        except Exception as e:                            # noqa: BLE001
            QMessageBox.warning(self, "Merge Field Work",
                                f"That file couldn't be opened: {e}")
            return None
        try:
            if other.needs_pass:
                raise fieldmerge.MergeError(
                    "That copy has a password: open it, take the password "
                    "off, and try again.")
            rep = fieldmerge.merge(v.doc, other)
        except fieldmerge.MergeError as e:
            QMessageBox.warning(self, "Merge Field Work", str(e))
            return None
        finally:
            other.close()
        self._project_edited()
        for name in ("_daily_dlg", "_quality_dlg"):
            dlg = getattr(self, name, None)
            if dlg is not None and hasattr(dlg, "refresh"):
                try:
                    dlg.refresh()
                except Exception:                         # noqa: BLE001
                    log.debug("not refreshed", exc_info=True)
        if not quiet:
            lines = [fieldmerge.summary(rep)]
            for title, xs in (("Punch items added", rep["punch"]["added"]),
                              ("Brought up to date",
                               rep["punch"]["updated"]),
                              ("Daily logs added", rep["daily"]["added"]),
                              ("Daily logs joined", rep["daily"]["merged"])):
                if xs:
                    lines.append(f"{title}: " + ", ".join(xs))
            lines.append("Where the two copies wrote a day differently, "
                         "both are kept (marked \"From the other copy\"). "
                         "Save the PDF to keep the merged copy.")
            QMessageBox.information(self, "Merge Field Work",
                                    "\n\n".join(lines))
        return rep

    def open_field_pin(self, kind, key):
        if kind == "walk":
            return self.site_walk(key)
        dlg = self.quality(0)
        if dlg is not None:
            dlg.edit_item(key)
        return dlg

    def multi_item_takeoff(self, show=True, styles=None, drawn=None):
        """Takeoff > Multi-Item Takeoff (Dec 12): pick several items, then one traced
        shape is taken off as each of them (multi_item.py). With `styles`
        and `drawn` given (tests), no dialog."""
        v = self._view
        if not v:
            return None
        from . import multi_item_ui
        if styles is None:
            dlg = multi_item_ui.MultiItemDialog(
                self, last=getattr(self, "_multi_last", None))
            if not show or dlg.exec() != QDialog.Accepted:
                return dlg if not show else None
            styles, drawn = dlg.styles, dlg.draw.currentData()
            self._multi_last = {"tools": dlg.names, "typed": dlg.text}
        tool = "measure_area" if drawn == "area" else "measure_polylength"
        self.set_tool(tool, ask=False)
        if v.tool != tool:
            return None                       # no scale: Calibrate instead
        v.style = {}
        v.multi_styles = [dict(s) for s in styles]
        names = ", ".join(s.get("subject", "?") for s in styles)
        self._flash(f"Multi-Item Takeoff: {names} - draw the "
                    f"{'outline' if drawn == 'area' else 'run'}; another "
                    "tool ends it", 6000)
        return v.multi_styles

    def _rfi_edited(self):
        """The RFI log changed: Project Center's RFI list follows."""
        self._rfi_sync(record=False)
        self._doc_edited()

    def _rfi_sync(self, record=True):
        """The drawing's RFI log and the job's Project Center RFI list in
        step (app/rfilink.py), when this PDF is in a Project Center job
        folder. Returns what changed, or None."""
        v = self._view
        if not v or self._rfi_syncing or v.doc is None or v.doc.is_closed:
            return None
        from . import rfilink
        path = getattr(v, "_path", None) or self._path
        store = rfilink.store_for(path)
        if store is None:
            return None
        self._rfi_syncing = True
        try:
            res = rfilink.sync(v.doc, path, store)
        finally:
            self._rfi_syncing = False
        if not getattr(store, "_qs_rfi_watch", False):
            # an RFI answered or closed in Project Center comes back here
            store._qs_rfi_watch = True
            import weakref
            me = weakref.ref(self)

            def changed(coll, me=me):
                w = me()
                if w is not None and coll == rfilink.COLL and \
                        not w._rfi_syncing:
                    QTimer.singleShot(0, w._rfi_sync)
            store.listeners.append(changed)
        # (a push changes only Project Center and the link's stamp)
        if res and any(res[k] for k in ("created", "pulled", "unlinked")):
            self.rfis.refresh()
            v.update()
            if record:
                self._doc_edited()
            else:
                v.mark_dirty()
        return res

    def _plan_files_to_chat(self, doc, fresh, items):
        """Team Chat (Dec 12): new plan files are posted to the channels
        that asked for addenda, and with the Addenda Gate workflow step on,
        addenda are logged at once. Returns the files still to offer."""
        try:
            from . import chatpost, planwatch
            if not chatpost.active():
                return items
            from .chatpost_ui import _job_of
            path = self._path or ""
            job = _job_of(path) if path else ""
            job = job or os.path.splitext(os.path.basename(path))[0]
            logged = []
            if chatpost.config()["flows"].get("addenda_gate"):
                adds = [it for it in fresh if it["kind"] == "Addenda"]
                if adds:
                    planwatch.log_addenda(doc, adds)
                    planwatch.mark_seen(doc, adds)
                    self._doc_edited()
                    logged = adds
                    self._flash(f"{len(adds)} addendum(s) from the plan "
                                "folder logged in the Addenda Gate - price "
                                "each before the bid goes out", 9000)
            chatpost.on_plan_files(job, fresh, len(logged), path)
            done = {it["rel"] for it in logged}
            return [it for it in items if it["rel"] not in done]
        except Exception:                                 # noqa: BLE001
            log.info("team chat: plan files", exc_info=True)
            return items

    def model_clashes(self, path_a=None, path_b=None, show=True):
        """Check Model Clashes (Dec 12): where one IFC model's elements run
        into another's (ifcclash_ui.py). Works with no PDF open."""
        from . import ifcclash_ui
        if show:
            return ifcclash_ui.show(self, path_a, path_b)
        return ifcclash_ui.ClashDialog(self, path_a, path_b)

    def _update_jobcost_link(self):
        """Rewrite the Estimating Link file linked to this drawing (Dec 12)."""
        tab, v = self._tab, self._view
        if not v or not tab or not tab.path:
            return
        from . import estlink
        if not estlink.link_for(tab.path):
            return
        msg = estlink.update(v.doc, tab.path)
        if msg:
            self._flash(msg)

    def estlink_link(self):
        """Takeoff > Estimating Link > Estimating Link."""
        from . import estlink_ui
        return estlink_ui.open_dialog(self)

    def jobcost_find_line(self, text=None):
        """Takeoff > Estimating Link > Find Estimate Line (QS Ref)."""
        from . import estlink_ui
        return estlink_ui.find_line(self, text)

    @staticmethod
    def _civilest_pages(doc, scales):
        """Utility plan sheets with a scale (title blocks read only on the
        scaled sheets first; the whole set only if none of those match)."""
        from . import heavy
        scaled = sorted(scales)
        pages = heavy.pipe_plan_pages(doc, scaled)
        if not pages:
            pages = [p for p in heavy.pipe_plan_pages(
                doc, heavy.civil_pages(doc), loose=True) if p in scales]
        return pages

    def _civilest_in_background(self, v, pages, scales, folder, soil):
        """The civil takeoff behind the Civil Estimating export reads every pipe
        sheet and can take minutes on a big set, so it runs on a worker
        thread (on its own copy of the PDF) while the window stays usable;
        the export carries on when it's done."""
        import fitz
        from PySide6.QtWidgets import QProgressDialog
        from . import bg, civiltakeoff
        data = v.doc.tobytes()
        dlg = QProgressDialog(
            "Finding and reading the civil sheets for CivilBid... "
            "You can keep working; this window closes when it's done.",
            "Hide", 0, 0, self)
        dlg.setWindowTitle("Export to CivilBid")
        dlg.setMinimumDuration(0)
        dlg.setWindowModality(Qt.NonModal)
        dlg.show()
        self._hb_progress = dlg

        def work():
            doc = fitz.open("pdf", data)
            try:
                found = pages if pages is not None else \
                    self._civilest_pages(doc, scales)
                if not found:
                    return None
                return civiltakeoff.takeoff(doc, found, scales)
            finally:
                doc.close()

        def done(result):
            dlg.close()
            self._hb_progress = None
            if result is None:
                QMessageBox.information(
                    self, "Export to CivilBid",
                    "No civil plan sheet with a scale was found. Set the "
                    "scale on the utility plans (Takeoff > Auto Scale) and "
                    "try again.")
                return
            self.export_civilest(folder, soil, result=result)

        def failed(msg):
            dlg.close()
            self._hb_progress = None
            QMessageBox.warning(self, "Export to CivilBid",
                                f"The civil takeoff failed:\n{msg}")
        self._flash("CivilBid export: reading the civil sheets in the "
                    "background...")
        bg.run(work, done, failed, self)
        return None

    def track_bid_opens(self, on=None):
        """Project > Track When Bid Invitations Are Opened."""
        from . import gcportal_ui
        return gcportal_ui.track_opens(self, on)

    def mcloud_link(self, modal=False):
        """Project > Model Cloud Link (mcloud_ui.py, Dec 12)."""
        from . import mcloud_ui
        return mcloud_ui.show_for_window(self, modal)

    def gcportal_link(self, modal=False):
        """Project > GC Portal Link (gcportal_ui.py)."""
        from . import gcportal_ui
        return gcportal_ui.show_for_window(self, modal)

    def field_calculations(self, show=True):
        """Document > Field Calculations (Dec 11): number formats and
        calculations for a form's text fields, as PDF form field
        properties set them."""
        from .formcalc_ui import FieldCalcDialog
        if not self._view:
            return None
        view = self._view

        def apply(payload):
            page = next((i for i, pg in enumerate(view.doc)
                         for w in pg.widgets() or []
                         if w.field_name == payload["name"]), 0)
            n = view.apply_marks([(page, "set_field_calc", payload)])
            return n
        dlg = FieldCalcDialog(view.doc, apply, self)
        if show:
            dlg.exec()
        return dlg
