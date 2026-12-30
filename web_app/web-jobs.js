// QuantiSheet on the web - jobs: saved and reopened locally in the
// browser, no cloud.
//
// A job is the PDF itself, as on the desktop: Save Job downloads the PDF
// with every edit written in and the takeoff carried inside it, and the
// same file opens again here or in QuantiSheet on a PC.
//
//   * the desktop's own takeoff in a PDF (measurement annotations with
//     subject "Takeoff:<type>:<value>:<unit>:<name>", and the page scales
//     in its embedded quantisheet_scale.json) is shown here when the job
//     opens - lengths, areas, cut-outs and counts;
//   * takeoff made here goes inside the PDF as quantisheet_webmarks.json
//     (the same clicks-and-scales format the add-on hands over); the
//     desktop takes it in when it opens the job and works the quantities
//     out itself (app/webmarks.py), so a quantity has one source;
//   * a desktop measurement erased or moved here is taken out of the PDF
//     on Save Job (a moved one goes back in as a web measurement);
//   * recent jobs are kept in this browser (IndexedDB), never uploaded:
//     the first screen lists them to open again.
(function () {
  "use strict";
  const EMB = "quantisheet_webmarks.json";
  const SCALES = "quantisheet_scale.json";
  // jobs saved before the rename carry it as pdfstudio_scale.json (the
  // desktop converts the name on open; real jobs like that exist)
  const SCALES_OLD = "pdfstudio_scale.json";
  const KINDS = { length: "length", area: "area", count: "count" };
  const DB = "quantisheet-web", STORE = "jobs", MOST = 12, BIG = 150 * 1024 * 1024;

  // ---- the desktop's takeoff, read from the PDF's bytes ------------------
  function text(v) {
    if (!v) return "";
    try { return v.decodeText ? v.decodeText() : String(v); } catch (e) { return ""; }
  }

  function nums(PDFLib, doc, arr) {
    if (!(arr instanceof PDFLib.PDFArray)) return [];
    return arr.asArray().map((x) => {
      const v = doc.context.lookup(x) || x;
      return v.asNumber ? v.asNumber() : NaN;
    });
  }

  // a measurement's points: a shape's Vertices, or the two ends (L) of a
  // straight line - a wall or a pipe run taken off between two points
  function verts(PDFLib, doc, a) {
    const N = PDFLib.PDFName;
    const v = nums(PDFLib, doc, a.lookup(N.of("Vertices")));
    if (v.length >= 4) return v;
    const l = nums(PDFLib, doc, a.lookup(N.of("L")));
    return l.length === 4 ? l : v;
  }

  // [{page, type, group, pts, key}] - each desktop measurement this page
  // set can show, plus how many of other kinds were left as they are
  function deskMarks(PDFLib, doc) {
    const N = PDFLib.PDFName;
    const out = [];
    let other = 0;
    doc.getPages().forEach((page, pi) => {
      const annots = page.node.lookup(N.of("Annots"));
      if (!(annots instanceof PDFLib.PDFArray)) return;
      for (let i = 0; i < annots.size(); i++) {
        const a = annots.lookup(i);
        if (!a || !a.lookup) continue;
        const subj = text(a.lookup(N.of("Subj")));
        if (!subj.startsWith("Takeoff:")) continue;
        const parts = subj.split(":");
        let type = parts[1] || "";
        const group = parts[4] || "";
        const parent = parts[5] || "";
        if (type === "area" && parent) type = "cutout";
        let pts = [];
        const v = verts(PDFLib, doc, a);
        if (v.length >= 4) for (let k = 0; k + 1 < v.length; k += 2) pts.push([v[k], v[k + 1]]);
        if (type === "count") {
          const r = nums(PDFLib, doc, a.lookup(N.of("Rect")));
          if (r.length === 4) pts = [[(r[0] + r[2]) / 2, (r[1] + r[3]) / 2]];
        }
        // a quantity worked out, not drawn (wall paint: an area carried
        // on a wall's line) can't be shown from its points: it stays in
        // the PDF as it is, and the estimate counts it
        if (!(type in KINDS || type === "cutout") || !pts.length || !drawn(type, pts) ||
            pts.some((p) => !isFinite(p[0]) || !isFinite(p[1]))) {
          other++;
          continue;
        }
        // a typical count set on a computer (PSMult, Dec 23)
        const mo = a.lookup(N.of("PSMult")), mv = mo && mo.asNumber ? mo.asNumber() : NaN;
        const mult = mv > 0 && mv !== 1 && mv <= 1e6 ? mv : 0;
        out.push(Object.assign({ page: pi, type, group, pts, key: keyOf(pi, type, pts) }, mult ? { mult } : {}));
      }
    });
    return { marks: out, other };
  }

  // Takeoff Areas drawn on a computer (Dec 23): rectangles with PSArea =
  // their name (app/takeoffareas.py), shown here and split the totals
  function deskAreas(PDFLib, doc) {
    const N = PDFLib.PDFName, out = [];
    doc.getPages().forEach((page, pi) => {
      const annots = page.node.lookup(N.of("Annots"));
      if (!(annots instanceof PDFLib.PDFArray)) return;
      for (let i = 0; i < annots.size(); i++) {
        const a = annots.lookup(i);
        if (!a || !a.lookup) continue;
        const name = text(a.lookup(N.of("PSArea"))).trim();
        if (!name) continue;
        const r = nums(PDFLib, doc, a.lookup(N.of("Rect")));
        if (r.length === 4 && r.every(isFinite)) out.push({ page: pi, name, pts: [[r[0], r[1]], [r[2], r[3]]], desk: true });
      }
    });
    return out;
  }

  // enough points for what it says it is (an area needs three)
  function drawn(type, pts) {
    return pts.length >= ({ area: 3, cutout: 3, length: 2 }[type] || 1);
  }

  function keyOf(page, type, pts) {
    return page + "|" + type + "|" + pts.map((p) => Math.round(p[0]) + "," + Math.round(p[1])).join(";");
  }

  // the desktop's page scales: {page: {ppu, unit}}
  async function deskScales(app) {
    try {
      const att = await app.pdfDocument.getAttachments();
      if (!att) return {};
      for (const v of Object.values(att)) {
        if ((v.filename || "") !== SCALES && (v.filename || "") !== SCALES_OLD) continue;
        const d = JSON.parse(new TextDecoder().decode(v.content));
        const out = {};
        for (const [k, sc] of Object.entries(d || {})) {
          if (sc && sc.ppu > 0 && typeof sc.unit === "string") {
            out[k] = { ppu: sc.ppu, unit: sc.unit, name: "" };
            // a separate vertical scale set on a computer stays with the page
            if (sc.ppu_y > 0 && sc.ppu_y !== sc.ppu) { out[k].ppu_y = sc.ppu_y; out[k].y_axis = sc.y_axis === "x" ? "x" : "y"; }
          }
        }
        return out;
      }
    } catch (e) { /* none */ }
    return {};
  }

  async function webMarksIn(app) {
    try {
      const att = await app.pdfDocument.getAttachments();
      for (const v of Object.values(att || {})) {
        if ((v.filename || "") === EMB) return JSON.parse(new TextDecoder().decode(v.content));
      }
    } catch (e) { /* none */ }
    return null;
  }

  // ---- opening a job -----------------------------------------------------
  // The job's takeoff (the desktop's plus what was made here before)
  // replaces what this browser kept for the file - unless the file
  // carries none, then this browser's own stays.
  async function opened(app) {
    const T = window.QSTakeoff;
    if (!T || typeof T.load !== "function" || !window.PDFLib) return null;
    const bytes = await app.pdfDocument.getData();
    let desk = { marks: [], other: 0 };
    let typical = [], areas = [];
    try {
      const doc = await window.PDFLib.PDFDocument.load(bytes, { ignoreEncryption: true, updateMetadata: false });
      desk = deskMarks(window.PDFLib, doc);
      typical = pageMults(window.PDFLib, doc);
      areas = deskAreas(window.PDFLib, doc);
    } catch (e) { console.warn("jobs: the PDF's takeoff couldn't be read", e); }
    const web = await webMarksIn(app);
    if (!desk.marks.length && !web && !typical.length && !areas.length) {
      if (QSJobs.reading && window.QSWeb && window.QSWeb.tell) window.QSWeb.tell("");
      return { desk: 0, web: 0, other: desk.other };
    }
    const scales = [];
    const seen = new Set();
    for (const sc of (web && web.scales) || []) {
      scales.push(sc);
      seen.add(sc.all ? "all" : String(sc.page));
    }
    const ds = await deskScales(app);
    for (const [k, sc] of Object.entries(ds)) {
      if (!seen.has(k) && !seen.has("all")) scales.push(Object.assign({ page: Number(k), all: false }, sc));
    }
    const marks = desk.marks.map((m) => Object.assign({ page: m.page, type: m.type, group: m.group, pts: m.pts,
                                                        desk: true, deskPts: m.pts.map((p) => [p[0], p[1]]) },
                                                      { deskGroup: m.group, deskColor: null },
                                                      m.mult ? { mult: m.mult, deskMult: m.mult } : {}));
    for (const m of (web && web.marks) || []) marks.push(m);
    T.load({ scales, marks, page_mult: typical, areas: areas.concat((web && web.areas) || []) });
    QSJobs.lastOpen = { desk: desk.marks.length, web: ((web && web.marks) || []).length, other: desk.other };
    return QSJobs.lastOpen;
  }

  // Typical Sheet (Dec 22): how many times each page's takeoff counts, kept
  // on the page itself as the desktop keeps it (PSPageMult, app/annotate.py)
  const PAGE_MULT = "PSPageMult";
  function pageMults(PDFLib, doc) {
    const out = [];
    doc.getPages().forEach((page, i) => {
      try {
        const v = page.node.get(PDFLib.PDFName.of(PAGE_MULT));
        const n = v && typeof v.asNumber === "function" ? v.asNumber() : NaN;
        if (Number.isFinite(n) && n > 0 && n !== 1) out.push({ page: i, n });
      } catch (e) { /* not set */ }
    });
    return out;
  }

  function writePageMults(PDFLib, doc, T) {
    if (!T || typeof T.pageMults !== "function") return;
    const want = T.pageMults();
    const key = PDFLib.PDFName.of(PAGE_MULT);
    doc.getPages().forEach((page, i) => {
      const n = want[i];
      if (n > 0 && n !== 1) page.node.set(key, PDFLib.PDFNumber.of(n));
      else if (page.node.has(key)) page.node.delete(key);
    });
  }

  // ---- saving a job --------------------------------------------------------
  function unchanged(m) {
    return m.desk && m.deskPts && m.deskPts.length === m.pts.length && (m.mult || 1) === (m.deskMult || 1) &&
      (m.deskGroup === undefined || (m.group || "") === (m.deskGroup || "")) &&
      (m.deskColor === undefined || JSON.stringify(m.color || null) === JSON.stringify(m.deskColor)) &&
      m.pts.every((p, i) => Math.abs(p[0] - m.deskPts[i][0]) < 0.01 && Math.abs(p[1] - m.deskPts[i][1]) < 0.01);
  }

  function removeEmbedded(PDFLib, doc, name) {
    const N = PDFLib.PDFName;
    try {
      const names = doc.catalog.lookup(N.of("Names"));
      const ef = names && names.lookup(N.of("EmbeddedFiles"));
      const arr = ef && ef.lookup(N.of("Names"));
      if (!(arr instanceof PDFLib.PDFArray)) return;
      const keep = [];
      const a = arr.asArray();
      for (let i = 0; i + 1 < a.length; i += 2) {
        const n = doc.context.lookup(a[i]) || a[i];
        if (text(n) !== name) keep.push(a[i], a[i + 1]);
      }
      ef.set(N.of("Names"), doc.context.obj(keep));
    } catch (e) { /* no name tree */ }
  }

  // The PDF to save: edits written in, desktop measurements erased or
  // moved here taken out, this browser's takeoff inside.
  async function jobBytes(app, open) {
    const PDFLib = window.PDFLib;
    const baked = !open && window.QSEdit && window.QSEdit.bake ? await window.QSEdit.bake() : null;
    const base = open || (baked ? baked.bytes : await app.pdfDocument.saveDocument());
    // a locked PDF's job is an unlocked copy (the user said yes: web-edit.js)
    const unlocked = !!open || !!(baked && baked.report && baked.report.unlocked);
    const doc = await PDFLib.PDFDocument.load(base, { ignoreEncryption: true, updateMetadata: false });
    const T = window.QSTakeoff;
    const all = T && T.marksFull ? T.marksFull() : [];
    const keepDesk = new Set(all.filter(unchanged).map((m) => keyOf(m.page, m.type, m.pts)));
    // desktop measurements no longer here (erased, moved, or on a page
    // that was deleted) come out of the PDF
    const N = PDFLib.PDFName;
    let removed = 0;
    doc.getPages().forEach((page, pi) => {
      const annots = page.node.lookup(N.of("Annots"));
      if (!(annots instanceof PDFLib.PDFArray)) return;
      const keep = [];
      for (let i = 0; i < annots.size(); i++) {
        const a = annots.lookup(i);
        const subj = a && a.lookup ? text(a.lookup(N.of("Subj"))) : "";
        if (subj.startsWith("Takeoff:")) {
          const parts = subj.split(":");
          let type = parts[1] || "";
          if (type === "area" && parts[5]) type = "cutout";
          let pts = [];
          const v = verts(PDFLib, doc, a);
          for (let k = 0; k + 1 < v.length; k += 2) pts.push([v[k], v[k + 1]]);
          if (type === "count") {
            const r = nums(PDFLib, doc, a.lookup(N.of("Rect")));
            if (r.length === 4) pts = [[(r[0] + r[2]) / 2, (r[1] + r[3]) / 2]];
          }
          const shown = (type in KINDS || type === "cutout") && pts.length && drawn(type, pts);
          if (shown && !keepDesk.has(keyOf(pi, type, pts))) { removed++; continue; }
        }
        keep.push(annots.get(i));
      }
      if (keep.length !== annots.size()) page.node.set(N.of("Annots"), doc.context.obj(keep));
    });
    // this browser's takeoff (all but the desktop's own, still in place)
    const d = T ? T.data() : { scales: [], marks: [] };
    // each with everything data() carries (Dec 22: the scale it was taken
    // at, its colour, a wall height, depth, pitch, rise and openings were
    // dropped here, so a measurement at a detail's scale came back at the
    // page's and wall areas came back as plain lengths)
    const full = (d && d.marks) || [];
    const mine = all.map((m, i) => [m, full[i]]).filter(([m]) => !unchanged(m))
      .map(([m, f]) => (f && f.page === m.page && f.type === m.type ? f
        : { page: m.page, type: m.type, group: m.group || "", pts: m.pts }));
    // Takeoff Areas made here (Dec 23; the computer's are in the PDF already)
    const areasHere = (d && d.areas) || [];
    const payload = Object.assign({ v: 1, scales: d.scales, marks: mine, from: "QuantiSheet web" },
                                  areasHere.length ? { areas: areasHere } : {});
    // a locked (encrypted) PDF: the takeoff and removed marks can't be
    // written into it (they'd be lost while the job said "saved")
    if (doc.isEncrypted && (removed || mine.length || d.scales.length || areasHere.length || (T && T.pageMults && Object.keys(T.pageMults()).length))) {
      // ...so they go into an unlocked copy, once the user says yes
      // (QSEdit.unlocked asks); a build without the PDF engine refuses
      if (!open && window.QSEdit && window.QSEdit.unlocked) {
        return jobBytes(app, await window.QSEdit.unlocked(base, "takeoff"));
      }
      throw (window.QSEdit && window.QSEdit.lockedError ? window.QSEdit.lockedError("takeoff")
        : new Error("this PDF is locked (encrypted by its owner), so the takeoff can't be written into it. Nothing was saved."));
    }
    writePageMults(PDFLib, doc, T);
    removeEmbedded(PDFLib, doc, EMB);
    if (mine.length || d.scales.length || areasHere.length) {
      await doc.attach(new TextEncoder().encode(JSON.stringify(payload)), EMB,
                       { mimeType: "application/json", description: "QuantiSheet takeoff made in the web version" });
    }
    // no object streams: pdf-lib writes some big spec books' object
    // streams so that the desktop's PDF reader (and the Python tools here)
    // see no pages at all (a real 389-page project manual, Dec 8)
    return { bytes: await doc.save({ useObjectStreams: false }), removed, web: mine.length, unlocked };
  }

  // ---- this browser's recent jobs (IndexedDB) ------------------------------
  function db() {
    return new Promise((res, rej) => {
      let q;
      try { q = indexedDB.open(DB, 1); } catch (e) { rej(e); return; }
      q.onupgradeneeded = () => q.result.createObjectStore(STORE, { keyPath: "name" });
      q.onsuccess = () => res(q.result);
      q.onerror = () => rej(q.error);
    });
  }

  async function tx(mode, fn) {
    const d = await db();
    return new Promise((res, rej) => {
      const t = d.transaction(STORE, mode);
      const s = t.objectStore(STORE);
      let out;
      Promise.resolve(fn(s)).then((v) => { out = v; });
      t.oncomplete = () => { d.close(); res(out); };
      t.onerror = () => { d.close(); rej(t.error); };
    });
  }

  function req(r) { return new Promise((res, rej) => { r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); }); }

  async function list() {
    try {
      const all = await tx("readonly", (s) => req(s.getAll()));
      return (all || []).map((j) => ({ name: j.name, at: j.at, size: j.size }))
        .sort((a, b) => b.at - a.at);
    } catch (e) { return []; }
  }

  async function remember(name, bytes) {
    try {
      if (bytes.length > BIG) return false;
      await tx("readwrite", (s) => s.put({ name, at: Date.now(), size: bytes.length, bytes }));
      const all = await list();
      let total = 0;
      for (const [i, j] of all.entries()) {
        total += j.size;
        if (i >= MOST || total > BIG * 2) await tx("readwrite", (s) => req(s.delete(j.name)));
      }
      return true;
    } catch (e) { return false; }
  }

  async function fetchJob(name) {
    try { return await tx("readonly", (s) => req(s.get(name))); } catch (e) { return null; }
  }

  async function forget(name) {
    try { await tx("readwrite", (s) => req(s.delete(name))); return true; } catch (e) { return false; }
  }

  // ---- buttons -----------------------------------------------------------
  function download(bytes, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  async function saveJob() {
    const app = window.PDFViewerApplication;
    const W = window.QSWeb || {};
    if (!app.pdfDocument) return W.tell && W.tell("Open a PDF first.");
    W.tell && W.tell("Saving the job…");
    try {
      const name = (W.name && W.name()) || "job.pdf";
      const got = await jobBytes(app);
      download(got.bytes, name);
      const kept = await remember(name, got.bytes);
      W.tell && W.tell("Job saved: " + name + (kept ? " (also kept in this browser's recent jobs)" : "") +
                       ". It opens here or in QuantiSheet on a PC." +
                       (got.unlocked ? " It is an unlocked copy: the locked PDF you opened wasn't changed." : ""));
      return got;
    } catch (e) {
      console.error("jobs:", e);
      W.tell && W.tell("The job couldn't be saved: " + (e && e.message));
      return null;
    }
  }

  async function openRecent(name) {
    const j = await fetchJob(name);
    const W = window.QSWeb || {};
    if (!j) return W.tell && W.tell("That job isn't in this browser any more.");
    if (W.setName) W.setName(name);
    await window.PDFViewerApplication.open({ data: j.bytes });
    return true;
  }

  // the first screen: this browser's recent jobs
  async function fillRecent() {
    const box = document.getElementById("qsWelcome");
    if (!box) return;
    let wrap = document.getElementById("qsRecent");
    const jobs = await list();
    if (!jobs.length) { if (wrap) wrap.remove(); return; }
    if (!wrap) {
      wrap = document.createElement("div");
      wrap.id = "qsRecent";
      wrap.style.cssText = "width:min(420px,92vw);text-align:left;margin-top:6px";
      box.appendChild(wrap);
    }
    wrap.innerHTML = "";
    const h = document.createElement("div");
    h.textContent = "Recent jobs (kept in this browser)";
    h.style.cssText = "font-weight:700;margin:4px 0;color:#1d2b29";
    wrap.appendChild(h);
    for (const j of jobs) {
      const row = document.createElement("div");
      row.style.cssText = "display:flex;align-items:center;gap:6px;padding:5px 0;border-top:1px solid #d5dedc";
      const b = document.createElement("button");
      b.type = "button";
      b.className = "qsRecentOpen";
      b.textContent = j.name;
      b.title = "Open this job";
      b.style.cssText = "flex:1;text-align:left;border:0;background:none;color:#0e6a60;" +
        "font:600 14px system-ui,sans-serif;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap";
      b.addEventListener("click", () => openRecent(j.name));
      const when = document.createElement("span");
      when.textContent = new Date(j.at).toLocaleDateString() + " · " + Math.max(1, Math.round(j.size / 1024)) + " KB";
      when.style.cssText = "color:#4d5f5c;font-size:12px;white-space:nowrap";
      const x = document.createElement("button");
      x.type = "button";
      x.textContent = "✕";
      x.title = "Remove from this browser (the saved file is not touched)";
      x.style.cssText = "border:1px solid #c9d3d1;border-radius:4px;background:#fff;cursor:pointer;height:24px";
      x.addEventListener("click", async () => { await forget(j.name); fillRecent(); });
      row.append(b, when, x);
      wrap.appendChild(row);
    }
  }

  const QSJobs = { saveJob, jobBytes, opened, list, remember, forget, openRecent, fillRecent,
                   deskMarks, EMB };
  window.QSJobs = QSJobs;

  function start() {
    const app = window.PDFViewerApplication;
    app.eventBus.on("documentloaded", () => {
      if (window.QSEdit && window.QSEdit.reloading) return;
      // after web-qs.js has set the file's takeoff key
      setTimeout(() => {
        // a big set takes a few seconds to read (8-10 s on 42 MB)
        const W0 = window.QSWeb || {};
        QSJobs.reading = setTimeout(() => { if (W0.tell) W0.tell("Reading the takeoff in this PDF…"); }, 700);
        opened(app).then((got) => {
          clearTimeout(QSJobs.reading);
          const W = window.QSWeb || {};
          if (got && (got.desk || got.web) && W.tell) {
            W.tell("Job opened: " + (got.desk + got.web) + " takeoff measurement" +
                   (got.desk + got.web === 1 ? "" : "s") + " from the file" +
                   (got.other ? " (" + got.other + " of other kinds kept as they are)" : "") + ".");
          }
        }).catch((e) => console.warn("jobs:", e));
      }, 0);
    });
    setTimeout(fillRecent, 300);
  }

  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("jobs:", e));
  });
})();
