// QuantiSheet on the web - Sync and Excel (Dec 12): the desktop's Sync
// Folder and Excel Live Sync (app/syncfolder.py and app/xlsync.py through
// app/webapi_sync.py and web-py.js), and the Regional Cost Database.
//
//   Sync Folder   the Bid Board and your cost edits shared with your other
//                 devices through a folder you already sync (OneDrive,
//                 Dropbox, Google Drive, iCloud Drive). Chrome and Edge
//                 pick the folder once and sync on their own every 90
//                 seconds while the page is open. iPhone, iPad and Android
//                 browsers can't open a folder: they open the one sync
//                 file (QuantiSheet Sync.qssync) from the Files app and
//                 save it back - a PC keeps that file current.
//   Excel         the open job and your own bid workbook kept in step both
//                 ways. Chrome and Edge watch the workbook and sync when it
//                 is saved; a phone or tablet picks the workbook, syncs,
//                 and saves the updated workbook back.
//   Conflicts     anything two devices changed at once: the later change
//                 was kept and the other is here to put back.
// Nothing is uploaded anywhere: files go between this device and the
// folder or file the person picks.
(function () {
  "use strict";
  const DB = "qs-sync", JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", SHEET = "/job/xlsync.xlsx";
  // the workbook keeps its own name here: the job's link names it
  const sheetAt = (name) => "/job/" + String(name || "bid.xlsx").replace(/[^\w.\- ]/g, "_");
  const ROOT = "/sync/QuantiSheet Sync", EVERY = 90000, XL_EVERY = 4000;
  let box = null, busy = false, tab = "folder", folderTimer = null, xlTimer = null, xlSeen = null;

  const W = () => window.QSWeb || {};
  const canFolder = () => typeof window.showDirectoryPicker === "function";
  const canFile = () => typeof window.showOpenFilePicker === "function";
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function money(v) { const n = Number(v || 0); return "$" + n.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }

  function css() {
    if (document.getElementById("qsSyncCss")) return;
    const s = document.createElement("style");
    s.id = "qsSyncCss";
    s.textContent =
      "#qsSync{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsSync .box{background:#f6f7f8;border-radius:14px;width:min(860px,97vw);height:min(720px,94vh);display:flex;flex-direction:column;" +
      "font:14px/1.45 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsSync .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 8px;background:#fff}#qsSync .hd b{font-size:19px;margin-right:auto}" +
      "#qsSync .tabs{display:flex;gap:6px;padding:0 18px 10px;background:#fff;border-bottom:1px solid #e5e7eb;overflow-x:auto}" +
      "#qsSync button,#qsSync input{font:14px system-ui,-apple-system,'Segoe UI',sans-serif}" +
      "#qsSync button{min-height:36px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;font-weight:600;cursor:pointer;flex:none}" +
      "#qsSync button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}#qsSync button.on{background:#e3f0ed;border-color:#0e6a60;color:#0e6a60}" +
      "#qsSync button:disabled{opacity:.45;cursor:default}" +
      "#qsSync .msg{padding:8px 18px 4px;color:#5f6470;font-size:13px;min-height:18px}#qsSync .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsSync .body{flex:1;overflow:auto;padding:6px 18px 18px;-webkit-overflow-scrolling:touch}" +
      "#qsSync .bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0 12px}" +
      "#qsSync .card{background:#fff;border:1px solid #e5e7eb;border-radius:10px;padding:10px 12px;margin:0 0 8px}" +
      "#qsSync .card .s{color:#5f6470;font-size:13px}#qsSync p{margin:6px 0 10px}" +
      "#qsSync input[type=text]{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 10px;min-width:0;flex:1}" +
      "#qsSync ol{margin:4px 0 10px 20px;padding:0}#qsSync .big{font-size:15px;font-weight:600}" +
      "@media (max-width: 700px){#qsSync .box{width:100vw;height:100vh;border-radius:0}#qsSync .hd{padding:12px 12px 6px}" +
      "#qsSync .tabs{padding:0 12px 8px}#qsSync .msg{padding:8px 12px 4px}#qsSync .body{padding:4px 12px 14px}}" +
      "@media (pointer: coarse){#qsSync button,#qsSync input[type=text]{min-height:44px;font-size:16px}}" +
      // an iPad's top row is full: there Sync is in the >> menu; a phone
      // has it in More tools
      "html body.qsTablet #qsWebSync{display:none!important}" +
      "html body.qsPhone #qsWebSync2{display:none!important}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebSync{display:none!important}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    if (!box) return;
    const m = box.querySelector(".msg");
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  // a file-system error from the browser can be a bare object
  function why(e) {
    if (e && e.message) return e.message;
    if (e && e.name) return e.name;
    return "Something went wrong (" + String(e && e.errno != null ? "error " + e.errno : e) + ").";
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    try { return await fn(); } catch (e) { say(why(e), true); console.error("sync:", e); return null; } finally { busy = false; }
  }

  // ---- stored handles (Chrome and Edge) ---------------------------------------
  function db() {
    return new Promise((res, rej) => {
      const q = indexedDB.open(DB, 1);
      q.onupgradeneeded = () => q.result.createObjectStore("h");
      q.onsuccess = () => res(q.result); q.onerror = () => rej(q.error);
    });
  }
  async function keep(key, h) { try { const d = await db(); d.transaction("h", "readwrite").objectStore("h").put(h, key); } catch (e) { /* not kept */ } }
  async function kept(key) {
    try {
      const d = await db();
      return await new Promise((res) => { const q = d.transaction("h").objectStore("h").get(key); q.onsuccess = () => res(q.result || null); q.onerror = () => res(null); });
    } catch (e) { return null; }
  }
  async function forget(key) { try { const d = await db(); d.transaction("h", "readwrite").objectStore("h").delete(key); } catch (e) { /* gone */ } }
  async function allowed(h, mode, ask) {
    if (!h || !h.queryPermission) return false;
    if ((await h.queryPermission({ mode })) === "granted") return true;
    if (!ask) return false;
    return (await h.requestPermission({ mode })) === "granted";
  }
  async function writeFile(dir, name, text) {
    const fh = await dir.getFileHandle(name, { create: true });
    const w = await fh.createWritable();
    await w.write(text);
    await w.close();
  }

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }
  // a phone's share sheet (Save to Files > OneDrive), else a download
  async function shareOrSave(bytes, name, type) {
    try {
      const f = new File([bytes], name, { type });
      if (navigator.canShare && navigator.canShare({ files: [f] })) {
        await navigator.share({ files: [f], title: name });
        return "shared";
      }
    } catch (e) { if (e && e.name === "AbortError") return "cancelled"; }
    download(bytes, name, type);
    return "downloaded";
  }
  function pickFile(accept) {
    return new Promise((res) => {
      const i = document.createElement("input");
      i.type = "file";
      if (accept) i.accept = accept;
      i.style.display = "none";
      i.addEventListener("change", () => { res(i.files && i.files[0] ? i.files[0] : null); i.remove(); });
      document.body.appendChild(i);
      i.click();
    });
  }

  // ---- the Sync Folder --------------------------------------------------------
  async function syncFolder(ask) {
    const h = await kept("folder");
    if (!h) return null;
    if (!(await allowed(h, "readwrite", ask))) {
      say("Allow QuantiSheet to use the sync folder again (Sync Now asks).", true);
      return null;
    }
    await window.QSPy.ready(say);
    await window.QSPy.call("sync_ready", {});
    const root = await h.getDirectoryHandle("QuantiSheet Sync", { create: true });
    const devs = await root.getDirectoryHandle("devices", { create: true });
    const files = {}, names = [];
    for await (const [name, fh] of devs.entries()) {
      if (fh.kind !== "file" || !/\.json$/i.test(name) || name.startsWith(".")) continue;
      try {
        files[ROOT + "/devices/" + name] = new Uint8Array(await (await fh.getFile()).arrayBuffer());
        names.push(name);
      } catch (e) { /* still syncing: next time */ }
    }
    try {
      const b = await root.getFileHandle("QuantiSheet Sync.qssync");
      files[ROOT + "/QuantiSheet Sync.qssync"] = new Uint8Array(await (await b.getFile()).arrayBuffer());
    } catch (e) { /* none yet */ }
    const r = await window.QSPy.call("sync_run", { names }, files);
    await writeFile(devs, r.mine_name, r.mine);
    await writeFile(root, "QuantiSheet Sync.qssync", r.bundle);
    await root.getDirectoryHandle("Jobs", { create: true });
    afterSync(r);
    return r;
  }

  function summary(r) {
    const ch = r.changed || {}, bits = [];
    if (ch.bidboard) bits.push(ch.bidboard + " bid(s) updated");
    if (ch.locations) bits.push(ch.locations + " cost factor(s) updated");
    if (r.conflicts && r.conflicts.length) bits.push(r.conflicts.length + " change(s) made on two devices at once (Conflicts: nothing was lost)");
    const n = r.devices ? " with " + r.devices + " device(s)" : "";
    return "Synced" + n + " at " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) + ": " + (bits.join(", ") || "everything was already the same") + ".";
  }

  function afterSync(r) {
    if (r && r.changed && r.changed.bidboard && window.QSBidBoard && document.getElementById("qsBidBoard")) {
      try { window.QSBidBoard.open(window.QSBidBoard.tab()); } catch (e) { /* closed */ }
    }
  }

  function startFolderTimer() {
    if (folderTimer || !canFolder()) return;
    folderTimer = setInterval(() => {
      if (busy || document.hidden) return;
      kept("folder").then((h) => h && syncFolder(false)).catch(() => null);
    }, EVERY);
  }

  async function folderTab(body) {
    const st = await window.QSPy.call("sync_status", {});
    const h = canFolder() ? await kept("folder") : null;
    body.innerHTML =
      "<p>Share the Bid Board and your cost edits with your other computers, phones and tablets through a folder you already " +
      "sync - OneDrive, Dropbox, Google Drive or iCloud Drive. No QuantiSheet server or account; each device writes only its own " +
      "file, so two devices never save over each other.</p>" +
      "<div class='bar'><label style='display:flex;gap:8px;align-items:center;flex:1'>This device<input type='text' data-x='name' value='" +
      esc(st.name) + "'></label></div>" +
      (canFolder() ?
        "<div class='card'><div class='big'>" + (h ? "Syncing with the folder " + esc(h.name) : "No folder chosen yet") + "</div>" +
        "<div class='s'>" + (st.synced ? "Last synced " + esc(st.synced.replace("T", " ").slice(0, 16)) + ". " : "") +
        "Syncs on its own every 90 seconds while QuantiSheet is open.</div>" +
        "<div class='bar'><button data-x='pick'>" + (h ? "Choose Another Folder…" : "Choose Folder…") + "</button>" +
        "<button class='main' data-x='now'" + (h ? "" : " disabled") + ">Sync Now</button>" +
        (h ? "<button data-x='stop'>Stop Syncing</button>" : "") + "</div>" +
        "<div class='s'>Pick the OneDrive, Dropbox or Google Drive folder on this computer (or a folder inside it). QuantiSheet makes a " +
        "\"QuantiSheet Sync\" folder in it.</div></div>"
      :
        "<div class='card'><div class='big'>On this device: the sync file</div>" +
        "<div class='s'>A phone or tablet browser can't open a whole folder, so it uses one file a PC keeps in the folder.</div>" +
        "<ol><li>Open Sync File, then in Files go to OneDrive (or Dropbox, Google Drive, iCloud Drive) &gt; QuantiSheet Sync &gt; " +
        "<b>QuantiSheet Sync.qssync</b>.</li><li>Make your changes (Bid Board).</li><li>Save Sync File and save it back to the same " +
        "place (Save to Files, replace).</li></ol>" +
        "<div class='bar'><button class='main' data-x='open'>Open Sync File…</button><button data-x='save'>Save Sync File</button></div>" +
        "<div class='s'>" + (st.synced ? "Last synced " + esc(st.synced.replace("T", " ").slice(0, 16)) + "." : "") + "</div></div>") +
      "<div class='bar'><button data-x='conf'>Conflicts" + (st.conflicts ? " (" + st.conflicts + ")" : "") + "</button>" +
      "<button data-x='regional'>Regional Cost Database…</button></div>";
    const q = (s) => body.querySelector(s);
    q("[data-x=name]").addEventListener("change", (e) => window.QSPy.call("sync_name", { name: e.target.value }));
    q("[data-x=conf]").onclick = () => showTab("conflicts");
    q("[data-x=regional]").onclick = () => { close(); if (window.QSCalc) window.QSCalc.openDialog("regional"); };
    if (canFolder()) {
      q("[data-x=pick]").onclick = () => run(async () => {
        let d;
        try { d = await window.showDirectoryPicker({ id: "qs-sync", mode: "readwrite" }); } catch (e) { return null; }
        await keep("folder", d);
        say("Syncing…");
        const r = await syncFolder(true);
        startFolderTimer();
        busy = false;
        await showTab("folder");
        if (r) say(summary(r));
        return r;
      });
      const now = q("[data-x=now]");
      if (now) now.onclick = () => run(async () => { say("Syncing…"); const r = await syncFolder(true); if (r) say(summary(r)); return r; });
      const stop = q("[data-x=stop]");
      if (stop) stop.onclick = () => run(async () => { await forget("folder"); busy = false; await showTab("folder"); say("Stopped. Everything stays on this device."); });
    } else {
      q("[data-x=open]").onclick = () => run(async () => {
        const f = await pickFile("");
        if (!f) return null;
        say("Merging…");
        const r = await window.QSPy.call("sync_take", { text: await f.text() });
        afterSync(r);
        say(summary(r) + " Save Sync File puts your changes back for the other devices.");
        return r;
      });
      q("[data-x=save]").onclick = () => run(async () => {
        const r = await window.QSPy.call("sync_make", {});
        const how = await shareOrSave(new TextEncoder().encode(r.bundle), r.name, "application/json");
        if (how !== "cancelled") say("Save it over QuantiSheet Sync.qssync in the QuantiSheet Sync folder; the other devices pick it up.");
        return r;
      });
    }
  }

  // ---- Excel Live Sync ---------------------------------------------------------
  function jobName() { return ((W().name && W().name()) || "job.pdf").replace(/\.pdf$/i, ""); }
  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) return null;
    const got = window.QSJobs ? await window.QSJobs.jobBytes(app) : { bytes: await app.pdfDocument.saveDocument() };
    return got.bytes;
  }

  async function xlRound(call, extra, sheetBytes, handle, name) {
    const at = sheetAt(name || (handle && handle.name));
    const bytes = await jobBytes();
    if (!bytes) throw new Error("Open the job's PDF first.");
    const r = await window.QSPy.call(call, Object.assign({ path: JOB, out: NEXT, sheet: at }, extra || {}),
                                     { [JOB]: bytes, [at]: sheetBytes });
    if (r.to_qs || r.changed_qs || r.doc_changed || call === "xl_resolve") {
      // Excel's prices (or the link's last-synced values) go into the job;
      // nothing changed, nothing reopened
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next, "Excel Live Sync");
    }
    if (r.sheet_changed) {
      const out = await window.QSPy.readFile(at);
      if (handle) {
        try {
          const w = await handle.createWritable();
          await w.write(out); await w.close();
          r.saved = "workbook";
        } catch (e) { r.waiting = "The workbook is open somewhere that won't let it be written (close it in Excel); QuantiSheet tries again."; }
      } else {
        r.download = out;
      }
    }
    return r;
  }

  function xlSay(r) {
    const bits = [];
    if (r.to_qs) bits.push(r.to_qs + " change(s) from Excel taken in");
    if (r.to_xl) bits.push(r.to_xl + " change(s) written to Excel");
    if (r.conflicts && r.conflicts.length) bits.push(r.conflicts.length + " changed on both sides (pick below)");
    if (r.waiting) bits.push(r.waiting);
    return (bits.join(", ") || "Already in step") + ". Estimate total " + money(r.total) + ". Save Job keeps it.";
  }

  async function xlHandle(ask) {
    const h = await kept("xl:" + jobName());
    if (!h) return null;
    return (await allowed(h, "readwrite", ask)) ? h : null;
  }

  async function xlTick() {
    if (busy || document.hidden || !window.PDFViewerApplication.pdfDocument) return;
    const h = await xlHandle(false);
    if (!h) return;
    const f = await h.getFile();
    const mark = f.lastModified + ":" + f.size;
    if (mark === xlSeen) return;
    busy = true;
    try {
      const r = await xlRound("xl_sync", {}, new Uint8Array(await f.arrayBuffer()), h);
      const g = await h.getFile();
      xlSeen = g.lastModified + ":" + g.size;
      if ((r.to_qs || (r.conflicts && r.conflicts.length)) && W().tell) W().tell("Excel Live Sync: " + xlSay(r));
      if (box && tab === "excel") await excelTab(box.querySelector(".body"), r);
    } catch (e) { console.warn("Excel Live Sync:", e); } finally { busy = false; }
  }
  function startXlTimer() { if (!xlTimer && canFile()) xlTimer = setInterval(xlTick, XL_EVERY); }

  async function excelTab(body, last) {
    if (!window.PDFViewerApplication.pdfDocument) {
      body.innerHTML = "<p>Open the job's PDF first: Excel Live Sync keeps that job's estimate and your own bid workbook in step.</p>";
      return;
    }
    await window.QSPy.ready(say);
    const bytes = await jobBytes();
    const info = (await window.QSPy.call("xl_link", { path: JOB }, { [JOB]: bytes })).link;
    const h = canFile() ? await kept("xl:" + jobName()) : null;
    const conf = (last && last.conflicts) || (info && info.conflicts) || [];
    body.innerHTML =
      "<p>Keep this job's estimate and your own bid workbook in step, both ways. QuantiSheet keeps one sheet in the workbook named " +
      "<b>QuantiSheet</b>: quantities and totals come from the takeoff; the yellow columns (waste, multiplier, unit cost, CSI code, " +
      "cost type) can be changed in Excel - even as formulas pointing at your own pricing sheet - and come back here. Every other " +
      "sheet is left as it is.</p>" +
      "<div class='card'><div class='big'>" + (info ? "Linked to " + esc(info.sheet) : "Not linked to a workbook yet") + "</div>" +
      "<div class='s'>" + (info && info.synced ? "Last synced " + esc(info.synced) + ", estimate total " + money(info.total) + ". " : "") +
      (canFile() ? (h ? "Synced on its own when the workbook is saved, while this page is open." : "") :
        "On a phone or tablet: Pick Workbook, then Save Workbook back to the same place.") + "</div>" +
      "<div class='bar'><button class='main' data-x='link'>" + (canFile() ? (h ? "Sync Now" : "Link a Workbook…") : "Pick Workbook…") + "</button>" +
      (canFile() && h ? "<button data-x='relink'>Link Another…</button>" : "") +
      "<button data-x='new'>New Workbook</button>" + (info ? "<button data-x='unlink'>Unlink</button>" : "") + "</div></div>" +
      (conf.length ? "<div class='card'><div class='big'>Changed on both sides</div><div class='s'>Neither was overwritten. Pick one:</div>" +
        conf.map((c, i) => "<div class='bar'><span style='flex:1'>" + esc(c.text) + "</span>" +
          "<button data-c='" + i + "' data-side='excel'>Use Excel's</button>" +
          (c.formula ? "" : "<button data-c='" + i + "' data-side='quantisheet'>Use QuantiSheet's</button>") + "</div>").join("") +
        "</div>" : "");
    const q = (s) => body.querySelector(s);
    let picked = null;
    const linkNew = async () => {
      if (canFile()) {
        let hh;
        try { [hh] = await window.showOpenFilePicker({ types: [{ description: "Excel workbook", accept: { "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": [".xlsx", ".xlsm"] } }] }); } catch (e) { return null; }
        if (!(await allowed(hh, "readwrite", true))) { say("QuantiSheet needs to be allowed to save the workbook.", true); return null; }
        await keep("xl:" + jobName(), hh);
        startXlTimer();
        return hh;
      }
      return null;
    };
    const doSync = async (hh) => {
      say("Syncing with Excel…");
      let sheetBytes, handle = null;
      if (hh) { handle = hh; sheetBytes = new Uint8Array(await (await hh.getFile()).arrayBuffer()); }
      else {
        picked = picked || await pickFile(".xlsx,.xlsm,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
        if (!picked) return null;
        sheetBytes = new Uint8Array(await picked.arrayBuffer());
      }
      const r = await xlRound("xl_sync", {}, sheetBytes, handle, picked && picked.name);
      if (handle) { const g = await handle.getFile(); xlSeen = g.lastModified + ":" + g.size; }
      say(xlSay(r));
      if (r.download) {
        const name = (picked && picked.name) || "bid.xlsx";
        const keepBtn = document.createElement("button");
        keepBtn.textContent = "Save Workbook"; keepBtn.className = "main";
        keepBtn.onclick = () => shareOrSave(r.download, name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
        busy = false;
        await excelTab(body, r);
        body.querySelector(".card .bar").appendChild(keepBtn);
        return r;
      }
      busy = false;
      await excelTab(body, r);
      return r;
    };
    q("[data-x=link]").onclick = () => run(async () => doSync(h ? await xlHandle(true) : (canFile() ? await linkNew() : null)));
    const rl = q("[data-x=relink]");
    if (rl) rl.onclick = () => run(async () => { const hh = await linkNew(); return hh ? doSync(hh) : null; });
    q("[data-x=new]").onclick = () => run(async () => {
      const r = await window.QSPy.call("xl_new", { out: SHEET });
      const b = await window.QSPy.readFile(SHEET);
      await shareOrSave(b, jobName() + " - Bid.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
      say("A new workbook was saved. Open it in Excel, then Link a Workbook (or Pick Workbook) and choose it.");
      return r;
    });
    const ul = q("[data-x=unlink]");
    if (ul) ul.onclick = () => run(async () => {
      const b = await jobBytes();
      await window.QSPy.call("xl_unlink", { path: JOB, out: NEXT }, { [JOB]: b });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      await forget("xl:" + jobName());
      busy = false;
      await excelTab(body);
      say("Unlinked. The workbook is left as it is. Save Job keeps it.");
    });
    for (const b of body.querySelectorAll("[data-c]")) {
      b.onclick = () => run(async () => {
        const c = conf[Number(b.dataset.c)];
        let sheetBytes, handle = null;
        if (canFile() && h) { handle = await xlHandle(true); sheetBytes = new Uint8Array(await (await handle.getFile()).arrayBuffer()); }
        else {
          picked = picked || await pickFile(".xlsx,.xlsm");
          if (!picked) return null;
          sheetBytes = new Uint8Array(await picked.arrayBuffer());
        }
        const r = await xlRound("xl_resolve", { choices: [[c.key, c.field, b.dataset.side]] }, sheetBytes, handle, picked && picked.name);
        say(xlSay(r));
        busy = false;
        await excelTab(body, r);
        if (r.download) await shareOrSave(r.download, (picked && picked.name) || "bid.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
        return r;
      });
    }
  }

  // ---- conflicts -------------------------------------------------------------
  async function conflictsTab(body) {
    const r = await window.QSPy.call("sync_conflicts", {});
    body.innerHTML = "<p>When two devices changed the same thing before syncing, the later change was kept and the other is listed " +
      "here. Put Back makes the other one the newest; the next sync shares it.</p>" +
      (r.conflicts.length ? r.conflicts.map((c) => "<div class='card'><div>" + esc(c.text) + "</div><div class='bar'>" +
        (c.kind === "field" ? "<button data-put='" + esc(c.id) + "'>Put Back the Other Value</button>" : "") +
        "<button data-dis='" + esc(c.id) + "'>Dismiss</button></div></div>").join("") : "<p><b>Nothing to look at.</b></p>");
    for (const b of body.querySelectorAll("[data-put]")) b.onclick = () => run(async () => { await window.QSPy.call("sync_put_back", { id: b.dataset.put }); busy = false; await conflictsTab(body); say("Put back."); });
    for (const b of body.querySelectorAll("[data-dis]")) b.onclick = () => run(async () => { await window.QSPy.call("sync_dismiss", { id: b.dataset.dis }); busy = false; await conflictsTab(body); });
  }

  // ---- the window ---------------------------------------------------------------
  const TABS = [["folder", "Sync Folder", folderTab], ["excel", "Excel Live Sync", excelTab], ["conflicts", "Conflicts", conflictsTab]];

  async function showTab(t) {
    tab = t;
    if (!box) return null;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.classList.toggle("on", b.dataset.t === t);
    say("");
    const body = box.querySelector(".body");
    body.innerHTML = "<p>Loading…</p>";
    try {
      await window.QSPy.ready(say);
      await TABS.find((x) => x[0] === t)[2](body);
    } catch (e) { say(e.message || String(e), true); }
    return t;
  }

  function close() { if (box) { box.remove(); box = null; } }

  function open(t) {
    css();
    close();
    box = document.createElement("div");
    box.id = "qsSync";
    box.innerHTML = "<div class='box'><div class='hd'><b>Sync and Excel</b><button data-x='close'>Close</button></div>" +
      "<div class='tabs'>" + TABS.map((x) => "<button data-t='" + x[0] + "'>" + x[1] + "</button>").join("") + "</div>" +
      "<div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector("[data-x=close]").onclick = close;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.onclick = () => showTab(b.dataset.t);
    return showTab(t || tab);
  }

  // ---- the buttons ----------------------------------------------------------
  const TIP = "Share the Bid Board and cost edits with your other devices through OneDrive, Dropbox or Google Drive; " +
    "keep the job and your Excel bid workbook in step";

  function startScreen() {
    const tools = document.getElementById("qsWelcomeTools");
    if (!tools || document.getElementById("qsWebSyncBig")) return;
    const near = document.getElementById("qsWebBidBoardBig") || document.getElementById("qsWebCalcBig");
    const b = (near || document.createElement("button")).cloneNode(false);
    b.id = "qsWebSyncBig"; b.type = "button"; b.textContent = "Sync"; b.title = TIP;
    b.addEventListener("click", () => open("folder"));
    if (near) near.after(b); else tools.appendChild(b);
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    startScreen();
    new MutationObserver(startScreen).observe(document.body, { childList: true });
    let anchor = null;
    for (let i = 0; i < 70 && !anchor; i++) {
      anchor = document.getElementById("qsWebBidBoard") || (i > 50 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebSync")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebSync"; b.textContent = "Sync"; b.title = TIP;
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsSyncMenu")) {
      const m = document.createElement("button");
      m.id = "qsSyncMenu"; m.type = "button"; m.className = "toolbarButton labeled"; m.title = TIP;
      m.innerHTML = "<span>Sync and Excel</span>";
      m.addEventListener("click", () => {
        const app = window.PDFViewerApplication;
        if (app.secondaryToolbar && app.secondaryToolbar.close) app.secondaryToolbar.close();
        open();
      });
      const after = document.getElementById("qsBidBoardMenu") || document.getElementById("secondaryPrint");
      if (after && menu.contains(after)) after.after(m); else menu.insertBefore(m, menu.firstChild);
    }
    const a2 = document.getElementById("qsWebBidBoard2") || document.getElementById("qsWebEstimate2");
    if (a2 && !document.getElementById("qsWebSync2")) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebSync2"; b2.textContent = "Sync"; b2.title = TIP;
      b2.addEventListener("click", () => open());
      a2.after(b2);
    }
    // a folder already chosen syncs on its own (Chrome and Edge keep the
    // permission for the visit once it's given)
    if (canFolder() && await kept("folder")) {
      startFolderTimer();
      setTimeout(() => { if (!busy) syncFolder(false).catch(() => null); }, 4000);
    }
    if (canFile()) startXlTimer();
  }

  window.QSSync = { open, close, showTab, syncFolder, tab: () => tab };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 120), 0)).catch((e) => console.error("sync:", e));
  });
})();
