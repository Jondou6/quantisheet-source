// QuantiSheet on the web - Auto Takeoff (Dec 10; Dec 29: inside the iPhone,
// iPad and Android apps only, never on quantisheet.com): automatic takeoff
// on a phone or a tablet. The desktop's own engines run
// here, on this device (app/webapi_auto.py through Pyodide, with OpenCV):
//
//   Scales        Auto Scale: every sheet's scale read and listed, set
//                 only where it is ticked
//   Count         Count Symbol (box one, find the rest) and Count by Label
//   Rooms & Walls rooms, walls, doors and wall paint on this sheet, least
//                 sure first; Auto Area (tap inside a room)
//   Trades        pipe and conduit runs, ductwork, steel, legend symbols
//   AI Takeoff    the whole set read and taken off, with its review list
//
// Nothing is uploaded and nothing here is a language model: the sheets'
// own lines and words are read. What is found is listed first; only what
// is ticked is written into the PDF, as the same measurements the desktop
// writes, and the page reloads with them (Save Job keeps them).
(function () {
  "use strict";
  const JOB = "/job/auto.pdf", NEXT = "/job/auto-next.pdf";
  const TABS = [["scale", "Scales"], ["count", "Count"], ["rooms", "Rooms & Walls"],
                ["similar", "Find Similar"], ["trade", "Trades"], ["ai", "AI Takeoff"]];
  const TYPE_NAMES = { rooms: "Room", walls: "Wall", doors: "Door", paint: "Wall paint", windows: "Window", similar: "Like it" };
  // AI Takeoff's wall choices, as on the desktop (kept on this device)
  const WALL_OPTS = "qsAutoWallOpts";
  const EXISTING = [["separate", "Existing walls: their own item"], ["exclude", "Existing walls: leave out"],
                    ["include", "Existing walls: take off with the new"]];
  function wallOpts() {
    let o = {};
    try { o = JSON.parse(localStorage.getItem(WALL_OPTS) || "{}") || {}; } catch (e) { o = {}; }
    return Object.assign({ height: 0, existing: "separate", paint_faces: false, windows: true, net: true, uno: true, rcp: true, symbols: true }, o);
  }
  function saveWallOpts(o) { try { localStorage.setItem(WALL_OPTS, JSON.stringify(o)); } catch (e) { /* private mode */ } }
  function existingSelect(cur) {
    return "<select data-x='existing' aria-label='Existing walls'>" +
      EXISTING.map((e) => "<option value='" + e[0] + "'" + (e[0] === cur ? " selected" : "") + ">" + esc(e[1]) + "</option>").join("") + "</select>";
  }
  const TRADES = [["pipes", "Pipe, conduit and other runs (this sheet)"],
                  ["ducts", "Ductwork (this sheet)"],
                  ["steel", "Steel framing (this sheet)"],
                  ["legend", "Fixtures and devices from the legends (every sheet)"]];
  const BIG_UNDO = 150 * 1024 * 1024;
  // one long step: the engine runs on the page's own thread
  const HOLD = "This can take several minutes on a big set. The page will not answer taps until it is done; keep it open.";
  let box = null, tab = "scale", queue = Promise.resolve(), waiting = 0;
  let stopAsked = false, written = false, undoBytes = null, loaded = false;
  const keepState = {};        // each tab's last results, while the PDF is open

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function app() { return window.PDFViewerApplication; }
  function curPage() { return Math.max(0, (app().page || 1) - 1); }
  function nPages() { return app().pagesCount || 0; }
  function num(v, d) { return Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }); }

  function css() {
    if (document.getElementById("qsAutoCss")) return;
    const s = document.createElement("style");
    s.id = "qsAutoCss";
    s.textContent =
      "#qsAuto{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsAuto .box{background:#fff;border-radius:8px;width:min(1000px,97vw);height:min(800px,94vh);display:flex;flex-direction:column;" +
      "font:14px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsAuto .tabs{display:flex;gap:4px;padding:8px 10px 0;border-bottom:1px solid #d5dedc;overflow-x:auto;-webkit-overflow-scrolling:touch}" +
      "#qsAuto .tabs button{flex:none;border:1px solid #d5dedc;border-bottom:0;border-radius:6px 6px 0 0;background:#f2f6f5;color:#1d2b29}" +
      "#qsAuto .tabs button.on{background:#0e6a60;color:#fff;border-color:#0e6a60}" +
      "#qsAuto .tabs .x{margin-left:auto;border:1px solid #0e6a60;border-radius:4px;background:#0e6a60;color:#fff;margin-bottom:6px}" +
      "#qsAuto button{height:32px;padding:0 10px;border:1px solid #0e6a60;border-radius:4px;background:#fff;color:#0e6a60;" +
      "font:600 13px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsAuto button.go{background:#0e6a60;color:#fff}" +
      "#qsAuto button:disabled{opacity:.45;cursor:default}" +
      "#qsAuto .top{display:flex;flex-wrap:wrap;gap:6px 8px;align-items:center;padding:8px 12px}" +
      "#qsAuto .top label{display:inline-flex;align-items:center;gap:5px}" +
      "#qsAuto input[type=text],#qsAuto input[type=number],#qsAuto select{height:32px;padding:0 6px;border:1px solid #9fb0ad;border-radius:4px;" +
      "font:14px system-ui,-apple-system,sans-serif;background:#fff;color:#1d2b29;min-width:0}" +
      "#qsAuto input[type=checkbox]{width:18px;height:18px;accent-color:#0e6a60;flex:none}" +
      "#qsAuto .hint{padding:0 12px 4px;color:#4d5f5c;font-size:13px}" +
      "#qsAuto .msg{padding:0 12px 6px;color:#1d2b29;font-size:13px;min-height:18px;font-weight:600}" +
      "#qsAuto .msg.warn{color:#b3261e}" +
      "#qsAuto .body{flex:1;overflow:auto;padding:0 12px 12px;-webkit-overflow-scrolling:touch}" +
      "#qsAuto table{border-collapse:collapse;width:100%}" +
      "#qsAuto th{position:sticky;top:0;background:#eef2f1;text-align:left;font-size:12px;padding:6px 6px;white-space:nowrap}" +
      "#qsAuto td{padding:5px 6px;border-top:1px solid #eef2f1;vertical-align:middle}" +
      "#qsAuto td.n,#qsAuto th.n{text-align:right;white-space:nowrap}" +
      "#qsAuto td input[type=text]{width:100%;box-sizing:border-box}" +
      "#qsAuto tr.ok td.st{color:#1c6b35;font-weight:600}#qsAuto tr.check td.st{color:#8a5a00;font-weight:600}" +
      "#qsAuto tr.none td.st,#qsAuto tr.missing td{color:#b3261e}" +
      "#qsAuto .note{color:#5d6d69;font-size:12px}" +
      "#qsAuto .warnbox{background:#fff1bd;border-radius:6px;padding:8px 10px;margin:6px 0}" +
      "#qsAuto .hits{display:grid;grid-template-columns:repeat(auto-fill,minmax(104px,1fr));gap:8px;margin-top:6px}" +
      "#qsAuto .hit{border:2px solid #d5dedc;border-radius:6px;padding:4px;text-align:center;font-size:12px;cursor:pointer;background:#fff;user-select:none}" +
      "#qsAuto .hit.on{border-color:#0e6a60;background:#e3f3ef}" +
      "#qsAuto .hit img{display:block;margin:0 auto 3px;max-width:96px;max-height:72px;image-rendering:auto}" +
      "#qsAuto .hit.review{border-style:dashed}" +
      "#qsAuto pre{white-space:pre-wrap;font:13px ui-monospace,Menlo,Consolas,monospace;background:#f2f6f5;border-radius:6px;padding:10px;margin:8px 0}" +
      "#qsAuto .foot{padding:6px 12px;border-top:1px solid #d5dedc;color:#5d6d69;font-size:12px;display:flex;gap:8px;align-items:center;flex-wrap:wrap}" +
      "#qsAuto .foot span{flex:1;min-width:200px}" +
      "#qsAuto.busy .top button,#qsAuto.busy .body button,#qsAuto.busy .tabs button:not(.x){pointer-events:none;opacity:.5}" +
      "#qsAuto .stop{display:none}#qsAuto.busy.canstop .stop{display:inline-block;pointer-events:auto!important;opacity:1!important}" +
      "#qsAuto.busy .qstop button{pointer-events:auto!important;opacity:1!important}" +
      "#qsAuto.away{display:none}" +
      "#qsAutoBack{position:fixed;left:50%;bottom:76px;transform:translateX(-50%);z-index:100002;background:#0e6a60;color:#fff;border:0;" +
      "border-radius:22px;padding:0 18px;min-height:44px;font:600 15px system-ui,-apple-system,sans-serif;box-shadow:0 4px 16px rgba(0,0,0,.3);cursor:pointer}" +
      ".qsAutoFlash{position:absolute;border:3px solid #d91a1a;background:rgba(217,26,26,.12);border-radius:4px;z-index:60;pointer-events:none}" +
      "@media (max-width: 700px){#qsAuto .box{width:100vw;height:100vh;height:100dvh;border-radius:0}" +
      "#qsAuto .hide-s{display:none}#qsAuto td,#qsAuto th{padding:5px 4px}}" +
      "@media (pointer: coarse){#qsAuto button{min-height:44px;min-width:44px;font-size:15px}" +
      "#qsAuto input[type=text],#qsAuto input[type=number],#qsAuto select{min-height:44px;font-size:16px}" +
      "#qsAuto input[type=checkbox]{width:24px;height:24px}#qsAuto td{padding:8px 6px}}" +
      // an iPad's top row is full: there Auto Takeoff is in the >> menu
      "html body.qsTablet #qsWebAuto{display:none!important}" +
      "html body.qsPhone #qsWebAuto2{display:none!important}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebAuto{display:none!important}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  // let the browser draw what was just said before Python holds the page
  function paint() { return new Promise((res) => setTimeout(res, 30)); }

  // taps never get lost: each job waits for the one before it
  function run(fn, canStop) {
    waiting++;
    stopAsked = false;
    if (box) { box.classList.add("busy"); box.classList.toggle("canstop", !!canStop); }
    const job = queue.then(async () => {
      try { return await fn(); } catch (e) {
        console.error("auto takeoff:", e, e && e.trace);
        say("That didn't work: " + (e && e.message), true);
        return null;
      } finally {
        if (--waiting === 0 && box) box.classList.remove("busy", "canstop");
      }
    });
    queue = job.catch(() => null);
    return job;
  }

  // ---- the engine ----------------------------------------------------------
  async function engine() {
    await window.QSPy.ready(say);
    if (loaded) return;
    say("Loading the drawing reader (first time only, about 14 MB)…");
    await paint();
    const got = await window.QSPy.ensure(["numpy", "opencv-python", "shapely"], say);
    if (!got.includes("opencv-python")) {
      throw new Error("automatic takeoff isn't in this build of the web version (its drawing reader is missing).");
    }
    loaded = true;
  }

  async function jobBytes() {
    const a = app();
    if (!a.pdfDocument) throw new Error("Open a PDF first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(a)).bytes : await a.pdfDocument.saveDocument();
  }

  // the job as it is now, handed to the engine once; later steps of the
  // same find read it there
  async function send() {
    await engine();
    const bytes = await jobBytes();
    await window.QSPy.call("auto_info", { path: JOB }, { [JOB]: bytes });
    return bytes;
  }

  function step(name, args) { return window.QSPy.call(name, Object.assign({ path: JOB }, args)); }

  // a call that writes measurements: the page reloads with the new PDF and
  // the Takeoff column reads them from it
  async function write(name, args) {
    const before = await send();
    const got = await step(name, Object.assign({ out: NEXT }, args));
    const next = await window.QSPy.readFile(NEXT);
    await swap(next);
    undoBytes = before.length <= BIG_UNDO ? before : null;
    written = true;
    foot();
    return got;
  }

  async function swap(bytes) {
    const a = app();
    const at = a.page;
    if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(bytes);
    else await a.open({ data: bytes });
    try { if (at && at <= a.pagesCount) a.page = at; } catch (e) { /* stays */ }
    if (window.QSJobs && window.QSJobs.opened) await window.QSJobs.opened(a);
  }

  // ---- going to a find on the sheet -----------------------------------------
  function away(on) {
    if (!box) return;
    box.classList.toggle("away", on);
    let b = document.getElementById("qsAutoBack");
    if (on && !b) {
      b = document.createElement("button");
      b.id = "qsAutoBack"; b.type = "button"; b.textContent = "Back to Auto Takeoff";
      b.onclick = () => away(false);
      document.body.appendChild(b);
    } else if (!on && b) {
      b.remove();
      for (const f of document.querySelectorAll(".qsAutoFlash")) f.remove();
    }
  }

  function show(page, rect) {
    const a = app();
    away(true);
    for (const f of document.querySelectorAll(".qsAutoFlash")) f.remove();
    a.page = page + 1;
    if (!rect) return;
    try {
      a.pdfViewer.scrollPageIntoView({ pageNumber: page + 1,
        destArray: [null, { name: "XYZ" }, rect[0] - 60, rect[3] + 60, null] });
    } catch (e) { /* the page is shown */ }
    let tries = 0;
    const mark = () => {
      const pv = a.pdfViewer.getPageView(page);
      if ((!pv || !pv.div || !pv.viewport) && tries++ < 20) return setTimeout(mark, 150);
      if (!pv || !pv.div || !box || !box.classList.contains("away")) return null;
      const r = pv.viewport.convertToViewportRectangle(rect);
      const k = pv.div.getBoundingClientRect().width / pv.viewport.width || 1;
      const f = document.createElement("div");
      f.className = "qsAutoFlash";
      const x0 = Math.min(r[0], r[2]) * k, y0 = Math.min(r[1], r[3]) * k;
      Object.assign(f.style, { left: (x0 - 6) + "px", top: (y0 - 6) + "px",
        width: (Math.abs(r[2] - r[0]) * k + 12) + "px", height: (Math.abs(r[3] - r[1]) * k + 12) + "px" });
      pv.div.appendChild(f);
      return null;
    };
    setTimeout(mark, 120);
  }

  // a bar across the top of the sheet while the person points at it
  function bar(text) {
    const b = document.createElement("div");
    b.id = "qsAutoBar";
    b.style.cssText = "position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:100003;background:#0e6a60;color:#fff;" +
      "padding:8px 12px;border-radius:8px;font:15px system-ui,sans-serif;display:flex;gap:12px;align-items:center;" +
      "box-shadow:0 4px 16px rgba(0,0,0,.25);max-width:94vw";
    b.innerHTML = "<span></span><button type='button' style='min-height:40px;padding:0 14px;border-radius:6px;border:0;font:inherit;flex:none'>Done</button>";
    b.firstChild.textContent = text;
    document.body.appendChild(b);
    return b;
  }

  // the person drags a box on the page they are looking at: {page, rect}
  // in PDF coordinates, or null
  function dragBox(text) {
    const a = app();
    const pno = curPage();
    const pv = a.pdfViewer.getPageView(pno);
    if (!pv || !pv.div) return Promise.resolve(null);
    if (window.QSTakeoff && window.QSTakeoff.stop) window.QSTakeoff.stop();
    box.classList.add("away");
    return new Promise((res) => {
      const div = pv.div;
      const cover = document.createElement("div");
      cover.id = "qsAutoDrag";
      cover.style.cssText = "position:absolute;inset:0;z-index:70;cursor:crosshair;touch-action:none;background:rgba(14,106,96,.06)";
      const sel = document.createElement("div");
      sel.style.cssText = "position:absolute;border:2px dashed #0e6a60;background:rgba(14,106,96,.12);display:none";
      cover.appendChild(sel);
      const b = bar(text);
      b.querySelector("button").textContent = "Cancel";
      div.appendChild(cover);
      let start = null;
      const done = (v) => { cover.remove(); b.remove(); if (box) box.classList.remove("away"); res(v); };
      b.querySelector("button").onclick = () => done(null);
      const at = (e) => { const r = div.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top, w: r.width }; };
      cover.addEventListener("pointerdown", (e) => { e.preventDefault(); cover.setPointerCapture(e.pointerId); start = at(e); sel.style.display = "block"; });
      cover.addEventListener("pointermove", (e) => {
        if (!start) return;
        const p = at(e);
        Object.assign(sel.style, { left: Math.min(start.x, p.x) + "px", top: Math.min(start.y, p.y) + "px",
          width: Math.abs(p.x - start.x) + "px", height: Math.abs(p.y - start.y) + "px" });
      });
      cover.addEventListener("pointerup", (e) => {
        if (!start) return;
        const p = at(e);
        if (Math.abs(p.x - start.x) < 6 || Math.abs(p.y - start.y) < 6) { start = null; sel.style.display = "none"; return; }
        const vp = pv.viewport;
        const k = vp.width / p.w;            // screen pixels -> viewport units
        const c1 = vp.convertToPdfPoint(start.x * k, start.y * k);
        const c2 = vp.convertToPdfPoint(p.x * k, p.y * k);
        done({ page: pno, rect: [Math.min(c1[0], c2[0]), Math.min(c1[1], c2[1]), Math.max(c1[0], c2[0]), Math.max(c1[1], c2[1])] });
      });
    });
  }

  // ---- small pieces of every tab ---------------------------------------------
  function whereHtml() {
    return "<label>On <select data-x='where'><option value='page'>this sheet</option><option value='all'>every sheet</option>" +
      "<option value='pick'>these sheets…</option></select></label>" +
      "<input type='text' data-x='pages' placeholder='1-3, 5' style='width:96px;display:none' aria-label='Sheets, for example 1-3, 5'>";
  }

  function wireWhere(top) {
    const w = top.querySelector("[data-x=where]"), p = top.querySelector("[data-x=pages]");
    w.onchange = () => { p.style.display = w.value === "pick" ? "" : "none"; };
  }

  function pagesOf(top) {
    const w = top.querySelector("[data-x=where]").value;
    const n = nPages();
    if (w === "page") return [curPage()];
    if (w === "all") return Array.from({ length: n }, (_, i) => i);
    const out = [];
    for (const part of top.querySelector("[data-x=pages]").value.split(",")) {
      const m = part.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/);
      if (!m) continue;
      const lo = Number(m[1]), hi = Number(m[2] || m[1]);
      for (let i = Math.min(lo, hi); i <= Math.max(lo, hi); i++) if (i >= 1 && i <= n && !out.includes(i - 1)) out.push(i - 1);
    }
    if (!out.length) throw new Error("type the sheets to read, for example 1-3, 5.");
    return out;
  }

  function allTick(body, on) { for (const c of body.querySelectorAll("input[data-k]")) if (!c.disabled) c.checked = on; }

  // ---- Scales ------------------------------------------------------------------
  function scaleTab(body, top, hint) {
    const st = keepState.scale || (keepState.scale = { rows: [], presets: [] });
    hint.textContent = "Reads the scale written on each sheet and checks it against the sheet's own dimension strings. " +
      "Nothing is set until you tick it and press Set.";
    top.innerHTML = whereHtml() + "<button class='go' data-a='find'>Find scales</button>" +
      "<button class='stop' data-a='stop'>Stop</button><button data-a='set' disabled>Set the ticked scales</button>";
    wireWhere(top);
    top.querySelector("[data-x=where]").value = "all";
    const draw = () => {
      if (!st.rows.length) { body.innerHTML = ""; top.querySelector("[data-a=set]").disabled = true; return; }
      const opts = (r) => {
        let h = r.ppu ? "<option value='found'>" + esc(r.label || "found") + "</option>" : "<option value=''>not found - pick one</option>";
        for (const [lab] of st.presets) if (lab !== r.label) h += "<option>" + esc(lab) + "</option>";
        return h;
      };
      body.innerHTML = "<table><thead><tr><th><input type='checkbox' data-all aria-label='Tick all'></th><th>Sheet</th><th>Scale</th>" +
        "<th class='hide-s'>Read from</th><th>Check</th></tr></thead><tbody>" +
        st.rows.map((r, i) => {
          const same = r.existing && r.ppu && Math.abs(r.existing - r.ppu) < 1e-6;
          const on = r.status === "ok" && !r.existing;
          const what = same ? "already set" : r.status === "ok" ? "OK" : r.status === "check" ? "Check" : "None";
          return "<tr class='" + esc(r.status) + "'><td><input type='checkbox' data-k='" + i + "'" + (on ? " checked" : "") +
            (r.ppu ? "" : " disabled") + " aria-label='Set page " + (r.page + 1) + "'></td>" +
            "<td><button data-go='" + i + "'>" + (r.page + 1) + "</button></td>" +
            "<td><select data-s='" + i + "' aria-label='Scale for page " + (r.page + 1) + "'>" + opts(r) + "</select></td>" +
            "<td class='hide-s'>" + esc(r.source || "") + "</td>" +
            "<td class='st'>" + what + (r.existing && !same ? " <span class='note'>(a scale is set here now)</span>" : "") +
            (r.note ? "<div class='note'>" + esc(r.note) + "</div>" : "") + "</td></tr>";
        }).join("") + "</tbody></table>";
      body.querySelector("[data-all]").onchange = (e) => allTick(body, e.target.checked);
      for (const s of body.querySelectorAll("select[data-s]")) {
        s.onchange = () => {
          const c = body.querySelector("input[data-k='" + s.dataset.s + "']");
          c.disabled = !s.value; c.checked = !!s.value;
        };
      }
      for (const b of body.querySelectorAll("[data-go]")) b.onclick = () => show(st.rows[Number(b.dataset.go)].page, null);
      top.querySelector("[data-a=set]").disabled = false;
    };
    top.querySelector("[data-a=stop]").onclick = () => { stopAsked = true; };
    top.querySelector("[data-a=find]").onclick = () => run(async () => {
      const pages = pagesOf(top);
      await send();
      st.rows = [];
      for (let i = 0; i < pages.length && !stopAsked; i++) {
        say("Reading sheet " + (pages[i] + 1) + " (" + (i + 1) + " of " + pages.length + ")…");
        await paint();
        const got = await step("auto_scale", { pages: [pages[i]] });
        st.presets = got.presets;
        st.rows.push(...got.rows);
      }
      draw();
      const ok = st.rows.filter((r) => r.status === "ok").length, chk = st.rows.filter((r) => r.status === "check").length;
      say(st.rows.length + " sheet" + (st.rows.length === 1 ? "" : "s") + " read: " + ok + " OK, " + chk + " to check, " +
          (st.rows.length - ok - chk) + " with no scale found." + (stopAsked ? " Stopped early." : ""));
    }, true);
    top.querySelector("[data-a=set]").onclick = () => run(async () => {
      const list = [];
      for (const c of body.querySelectorAll("input[data-k]:checked")) {
        const r = st.rows[Number(c.dataset.k)];
        const pick = body.querySelector("select[data-s='" + c.dataset.k + "']").value;
        if (pick === "found" && r.ppu) list.push({ page: r.page, ppu: r.ppu, unit: r.unit, name: r.label });
        else {
          const p = st.presets.find((x) => x[0] === pick);
          if (p) list.push({ page: r.page, ppu: p[1], unit: p[2], name: p[0] });
        }
      }
      if (!list.length) return say("Tick at least one sheet.", true);
      const n = window.QSTakeoff.setScales(list);
      for (const s of list) { const r = st.rows.find((x) => x.page === s.page); if (r) { r.existing = s.ppu; r.ppu = s.ppu; r.unit = s.unit; r.label = s.name; r.status = "ok"; r.note = ""; } }
      draw();
      return say("Scale set on " + n + " sheet" + (n === 1 ? "" : "s") + ". Change one any time under Scale in the Takeoff column.");
    });
    draw();
  }

  // ---- Count ---------------------------------------------------------------------
  function countTab(body, top, hint) {
    const st = keepState.count || (keepState.count = { hits: [], sample: "", name: "", how: "" });
    hint.textContent = "Count Symbol: drag a box around one symbol and every copy is found. Count by Label: type a tag such as WC-1. " +
      "Tick what is right, name it, and add it.";
    top.innerHTML = "<button class='go' data-a='box'>Box a symbol on this sheet</button>" + whereHtml() +
      "<label title='Also looks for the symbol turned to any angle. Slower.'><input type='checkbox' data-x='angle'>turned any way (slower)</label>" +
      "<label>only with tag <input type='text' data-x='tag' style='width:70px' placeholder='none'></label>" +
      "<button data-a='count' disabled>Count</button><button class='stop' data-a='stop'>Stop</button>" +
      "<span style='flex-basis:100%;height:0'></span>" +
      "<label>or count the label <input type='text' data-x='label' style='width:110px' placeholder='WC-1'></label><button data-a='label'>Find label</button>" +
      "<span style='flex-basis:100%;height:0'></span>" +
      "<button data-a='nolegend' title='Symbols drawn the same way again and again on this sheet, found with no legend and no sample'>No legend or sample? Find this sheet's symbols</button>";
    wireWhere(top);
    const drawSym = () => {
      const rows = st.sym.rows;
      body.innerHTML = "<div class='top' style='padding:6px 0'><button class='go' data-a='symadd'>Count ticked</button>" +
        "<span class='note'>Named from their shape where they are common ones: check each name (Show), rename any, untick what isn't a symbol.</span></div>" +
        "<table><thead><tr><th><input type='checkbox' data-all aria-label='Tick all'></th><th>Name</th><th class='n'>Copies</th><th class='hide-s'>Why</th><th></th></tr></thead><tbody>" +
        rows.map((r, i) => "<tr><td><input type='checkbox' data-k='" + i + "'" + (r.known ? " checked" : "") + " aria-label='Count this one'></td>" +
          "<td><input type='text' data-nm='" + i + "' value='" + esc(r.name) + "' aria-label='Name' style='width:180px'></td>" +
          "<td class='n'>" + r.n + "</td><td class='hide-s'>" + esc(r.why) + "</td>" +
          "<td>" + (r.rect ? "<button data-go='" + i + "'>Show</button>" : "") + "</td></tr>").join("") + "</tbody></table>";
      body.querySelector("[data-all]").onchange = (e) => allTick(body, e.target.checked);
      for (const b of body.querySelectorAll("[data-go]")) b.onclick = () => show(st.sym.page, rows[Number(b.dataset.go)].rect);
      body.querySelector("[data-a=symadd]").onclick = () => run(async () => {
        const picks = [...body.querySelectorAll("input[data-k]:checked")].map((c) => {
          const i = Number(c.dataset.k);
          return { id: rows[i].id, name: body.querySelector("[data-nm='" + i + "']").value.trim() };
        });
        if (!picks.length) return say("Tick at least one to count.", true);
        say("Counting…"); await paint();
        const got = await write("auto_symbols_add", { picks });
        st.sym = null; draw();
        return say("Counted " + got.added + ". They are in the Takeoff column and the estimate.");
      });
    };
    const draw = () => {
      top.querySelector("[data-a=count]").disabled = !st.sample;
      if (st.sym && st.sym.rows.length) return drawSym();
      let h = "";
      if (st.sample) h += "<div class='note' style='margin:4px 0'>Sample: <img src='" + st.sample + "' alt='the boxed symbol' style='max-height:48px;vertical-align:middle;border:1px solid #d5dedc'></div>";
      if (st.hits.length) {
        h += "<div class='top' style='padding:6px 0'><label>Name <input type='text' data-x='name' value='" + esc(st.name) + "' placeholder='Count' style='width:160px'></label>" +
          "<button class='go' data-a='add'>Add ticked to takeoff</button><button data-a='all'>Tick all</button><button data-a='none'>Untick all</button>" +
          "<span class='note' data-x='tally'></span></div>";
        h += "<div class='hits'>" + st.hits.map((x, i) =>
          "<div class='hit " + (x.on ? "on " : "") + (x.band === "review" ? "review" : "") + "' data-h='" + i + "' role='checkbox' tabindex='0' aria-checked='" + (x.on ? "true" : "false") + "'>" +
          (x.img ? "<img src='" + x.img + "' alt=''>" : "") + "p" + (x.page + 1) +
          (x.score != null ? " · " + Math.round(x.score * 100) + "%" : "") +
          "<div><button data-go='" + i + "' style='height:24px;min-height:32px;padding:0 6px;font-size:12px'>Show</button></div></div>").join("") + "</div>";
      }
      body.innerHTML = h;
      const tally = () => {
        const t = body.querySelector("[data-x=tally]");
        if (t) t.textContent = st.hits.filter((x) => x.on).length + " of " + st.hits.length + " ticked" +
          (st.hits.some((x) => x.band === "review") ? " (dashed: less sure, look before ticking)" : "");
      };
      tally();
      for (const d of body.querySelectorAll(".hit")) {
        const flip = () => {
          const x = st.hits[Number(d.dataset.h)];
          x.on = !x.on; d.classList.toggle("on", x.on); d.setAttribute("aria-checked", x.on ? "true" : "false"); tally();
        };
        d.onclick = (e) => { if (!e.target.closest("button")) flip(); };
        d.onkeydown = (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); flip(); } };
      }
      for (const b of body.querySelectorAll("[data-go]")) b.onclick = () => { const x = st.hits[Number(b.dataset.go)]; show(x.page, x.rect); };
      const nm = body.querySelector("[data-x=name]");
      if (nm) nm.oninput = () => { st.name = nm.value; };
      const on = (a, fn) => { const b = body.querySelector("[data-a=" + a + "]"); if (b) b.onclick = fn; };
      on("all", () => { st.hits.forEach((x) => { x.on = true; }); draw(); });
      on("none", () => { st.hits.forEach((x) => { x.on = false; }); draw(); });
      on("add", () => run(async () => {
        const picks = st.hits.map((x, i) => (x.on ? i : -1)).filter((i) => i >= 0);
        if (!picks.length) return say("Tick at least one to add.", true);
        say("Adding…"); await paint();
        const got = await write("auto_count_add", { name: st.name || "Count", picks });
        st.hits = []; st.sample = ""; draw();
        return say("Added " + got.added + " to the takeoff as “" + got.name + "”. They are in the Takeoff column and the estimate.");
      }));
    };
    top.querySelector("[data-a=stop]").onclick = () => { stopAsked = true; };
    top.querySelector("[data-a=box]").onclick = async () => {
      const got = await dragBox("Drag a box around one symbol");
      if (!got) return;
      run(async () => {
        say("Reading the symbol…"); await paint();
        await send();
        const r = await step("auto_count_begin", { page: got.page, rect: got.rect });
        st.sample = r.sample; st.hits = []; st.how = "symbol"; st.name = ""; st.sym = null;
        draw();
        say("Symbol boxed. Pick where to look, then press Count.");
      });
    };
    top.querySelector("[data-a=count]").onclick = () => run(async () => {
      const pages = pagesOf(top);
      const any = top.querySelector("[data-x=angle]").checked, tag = top.querySelector("[data-x=tag]").value.trim();
      await engine();
      st.hits = [];
      let secs = 0;
      for (let i = 0; i < pages.length && !stopAsked; i++) {
        say("Looking on sheet " + (pages[i] + 1) + " (" + (i + 1) + " of " + pages.length + ")" +
            (secs && pages.length > 1 ? ", about " + Math.ceil(secs / i * (pages.length - i) / 60) + " min left" : "") + "… " + st.hits.length + " found");
        await paint();
        const r = await step("auto_count_page", { page: pages[i], any_angle: any, tag });
        secs += r.seconds;
        for (const x of r.hits) st.hits.push(Object.assign(x, { on: x.band !== "review" }));
      }
      draw();
      say(st.hits.length + " found on " + pages.length + " sheet" + (pages.length === 1 ? "" : "s") + "." +
          (stopAsked ? " Stopped early." : "") + (st.hits.length ? " Look them over, then add the ticked ones." : " Try a tighter box, or tick turned any way."));
    }, true);
    top.querySelector("[data-a=nolegend]").onclick = () => run(async () => {
      say("Looking for symbols drawn again and again on sheet " + (curPage() + 1) + "…"); await paint();
      await send();
      const r = await step("auto_symbols", { page: curPage() });
      st.sym = { page: curPage(), rows: r.rows };
      draw();
      return say(r.rows.length ? r.rows.length + " kind" + (r.rows.length === 1 ? "" : "s") + " of symbol found on sheet " + (curPage() + 1) +
        " in " + r.seconds + " s. Nothing is counted until you press Count ticked." :
        "No symbol is drawn the same way three or more times on this sheet (a scanned sheet needs a sample: box one).", !r.rows.length);
    });
    top.querySelector("[data-a=label]").onclick = () => run(async () => {
      st.sym = null;
      const label = top.querySelector("[data-x=label]").value.trim();
      if (!label) return say("Type the label to count, for example WC-1.", true);
      say("Looking for " + label + "…"); await paint();
      await send();
      const r = await step("auto_count_label", { label, pages: pagesOf(top) });
      st.sample = ""; st.how = "label"; st.name = r.label;
      st.hits = r.hits.map((x) => Object.assign(x, { on: true }));
      draw();
      return say(r.hits.length + " found." + (r.left_out ? " " + r.left_out + " in title blocks, schedules, legends or notes were left out." : "") +
          (r.no_text ? " " + r.no_text + " sheet" + (r.no_text === 1 ? " has" : "s have") + " no words to read: run Make Searchable (OCR) on them first." : ""));
    });
    draw();
  }

  // ---- Rooms & Walls ---------------------------------------------------------------
  function roomsTab(body, top, hint) {
    const st = keepState.rooms || (keepState.rooms = { rows: [], note: "", page: null });
    hint.textContent = "Finds this sheet's rooms (floor area), walls (length by thickness) and doors (by width) from its linework. " +
      "Least sure first. Tick what is right; type over a name to put it under another item.";
    top.innerHTML = "<label><input type='checkbox' data-ty='rooms' checked>Rooms</label><label><input type='checkbox' data-ty='walls' checked>Walls</label>" +
      "<label><input type='checkbox' data-ty='doors' checked>Doors</label><label><input type='checkbox' data-ty='windows'>Windows (no tag)</label>" +
      "<label><input type='checkbox' data-ty='paint'>Wall paint</label>" + existingSelect(wallOpts().existing) +
      "<label class='ph' style='display:none'>height <input type='number' data-x='height' value='9' min='1' max='100' step='0.5' style='width:64px'> ft</label>" +
      "<label class='ph' style='display:none'><select data-x='sides'><option value='2'>both sides</option><option value='1'>one side</option></select></label>" +
      "<button class='go' data-a='find'>Find on this sheet</button><button data-a='tap'>Tap a room (Auto Area)</button>" +
      "<button data-a='add' disabled>Add ticked to takeoff</button>";
    const paintBox = top.querySelector("[data-ty=paint]");
    paintBox.onchange = () => { for (const e of top.querySelectorAll(".ph")) e.style.display = paintBox.checked ? "" : "none"; };
    const draw = () => {
      top.querySelector("[data-a=add]").disabled = !st.rows.some((r) => !r.missing);
      if (!st.rows.length) { body.innerHTML = ""; return; }
      body.innerHTML = (st.note ? "<div class='warnbox'>" + esc(st.note) + "</div>" : "") +
        "<table><thead><tr><th><input type='checkbox' data-all aria-label='Tick all'></th><th class='hide-s'>Kind</th><th>Item name</th>" +
        "<th class='n'>Quantity</th><th class='n'>Sure</th><th></th></tr></thead><tbody>" +
        st.rows.map((r, i) => "<tr class='" + (r.missing ? "missing" : "") + "'><td>" +
          (r.missing ? "" : "<input type='checkbox' data-k='" + i + "'" + (r.conf >= 0.8 ? " checked" : "") + " aria-label='Add " + esc(r.group) + "'>") + "</td>" +
          "<td class='hide-s'>" + esc(TYPE_NAMES[r.type] || r.type) + "</td>" +
          "<td>" + (r.missing ? esc(r.group) : "<input type='text' data-g='" + i + "' value='" + esc(r.group) + "' aria-label='Item name'>") + "</td>" +
          "<td class='n'>" + (r.missing ? "" : num(r.value, r.unit === "ea" ? 0 : 1) + " " + esc(r.unit)) + "</td>" +
          "<td class='n'>" + (r.missing ? "" : Math.round(r.conf * 100) + "%") + "</td>" +
          "<td>" + (r.rect ? "<button data-go='" + i + "'>Show</button>" : "") + "</td></tr>").join("") + "</tbody></table>";
      body.querySelector("[data-all]").onchange = (e) => allTick(body, e.target.checked);
      for (const b of body.querySelectorAll("[data-go]")) b.onclick = () => { const r = st.rows[Number(b.dataset.go)]; show(st.page, r.rect); };
    };
    top.querySelector("[data-a=find]").onclick = () => run(async () => {
      const types = [...top.querySelectorAll("[data-ty]:checked")].map((c) => c.dataset.ty);
      if (!types.length) return say("Tick what to take off: rooms, walls, doors, windows or wall paint.", true);
      say("Reading sheet " + (curPage() + 1) + "… (a large sheet can take a minute or two)"); await paint();
      await send();
      const o = wallOpts();
      o.existing = top.querySelector("[data-x=existing]").value;
      saveWallOpts(o);
      await step("auto_wall_options", { options: { existing: o.existing } });
      const r = await step("auto_rooms", { page: curPage(), types, wall_height: Number(top.querySelector("[data-x=height]").value) || null,
        paint_sides: Number(top.querySelector("[data-x=sides]").value) });
      st.rows = r.rows; st.note = r.note; st.page = curPage();
      draw();
      const miss = r.rows.filter((x) => x.missing).length, low = r.rows.filter((x) => !x.missing && x.conf < 0.8).length;
      return say((r.rows.length - miss) + " found on sheet " + (st.page + 1) + " in " + r.seconds + " s." +
          (low ? " " + low + " less sure (not ticked): look before adding." : "") +
          (miss ? " " + miss + " room tag" + (miss === 1 ? "" : "s") + " with no room found: draw " + (miss === 1 ? "it" : "them") + " by hand." : "") +
          (r.rows.length ? "" : " Is this a floor plan with vector linework?"));
    });
    top.querySelector("[data-a=add]").onclick = () => run(async () => {
      const picks = [...body.querySelectorAll("input[data-k]:checked")].map((c) => {
        const i = Number(c.dataset.k);
        return { id: st.rows[i].id, group: body.querySelector("input[data-g='" + i + "']").value.trim() };
      });
      if (!picks.length) return say("Tick at least one to add.", true);
      say("Adding…"); await paint();
      const got = await write("auto_rooms_add", { picks });
      st.rows = []; st.note = ""; draw();
      return say("Added " + got.added + " measurement" + (got.added === 1 ? "" : "s") + " to the takeoff.");
    });
    top.querySelector("[data-a=tap]").onclick = () => tapRooms();
    draw();
  }

  // Auto Area: each tap inside a room traces it and adds its floor area
  function tapRooms() {
    if (!window.QSTakeoff || !window.QSTakeoff.scaleOf) return;
    if (window.QSTakeoff.stop) window.QSTakeoff.stop();
    box.classList.add("away");
    const b = bar("Tap inside a room");
    const covers = [];
    let busy = false;
    const end = () => { for (const c of covers) c.remove(); b.remove(); if (box) box.classList.remove("away"); };
    b.querySelector("button").onclick = end;
    const cover = (pno) => {
      const pv = app().pdfViewer.getPageView(pno);
      if (!pv || !pv.div || pv.div.querySelector(".qsAutoTap")) return;
      const c = document.createElement("div");
      c.className = "qsAutoTap";
      c.style.cssText = "position:absolute;inset:0;z-index:70;cursor:crosshair";
      c.addEventListener("click", async (e) => {
        if (busy) return;
        const r = pv.div.getBoundingClientRect();
        const k = pv.viewport.width / r.width;
        const pt = pv.viewport.convertToPdfPoint((e.clientX - r.left) * k, (e.clientY - r.top) * k);
        busy = true;
        b.firstChild.textContent = "Tracing the room…";
        await paint();
        try {
          const before = await send();
          const got = await step("auto_room_at", { out: NEXT, page: pno, pt });
          for (const x of covers.splice(0)) x.remove();
          await swap(await window.QSPy.readFile(NEXT));
          undoBytes = before.length <= BIG_UNDO ? before : null; written = true; foot();
          b.firstChild.textContent = (got.name || "Room") + ": " + num(got.value, 2) + " " + got.unit +
            (got.tag_sf ? " (its tag says " + num(got.tag_sf, 0) + " SF)" : "") + ". Tap the next room, or Done.";
          setTimeout(() => cover(pno), 400);
        } catch (err) {
          console.warn("auto area:", err && err.message);
          b.firstChild.textContent = String((err && err.message) || "Couldn't trace that room.") + " Tap another spot, or Done.";
        }
        busy = false;
      });
      pv.div.appendChild(c);
      covers.push(c);
    };
    cover(curPage());
  }

  // ---- Trades ------------------------------------------------------------------------
  function tradeTab(body, top, hint) {
    const st = keepState.trade || (keepState.trade = { rows: [], heads: [], kind: "pipes", note: "" });
    hint.textContent = "Runs are grouped by line style and named from the size tag printed beside them; ducts are sized from their tags; " +
      "steel takes the line beside each shape tag; legend symbols are counted on every sheet.";
    top.innerHTML = "<label>Take off <select data-x='kind'>" + TRADES.map((t) => "<option value='" + t[0] + "'>" + esc(t[1]) + "</option>").join("") +
      "</select></label><button class='go' data-a='find'>Find</button>" +
      "<button data-a='add' disabled>Add ticked to takeoff</button>";
    top.querySelector("[data-x=kind]").value = st.kind;
    const draw = () => {
      top.querySelector("[data-a=add]").disabled = !st.rows.length;
      if (!st.heads.length) { body.innerHTML = ""; return; }
      body.innerHTML = (st.note ? "<div class='note' style='margin:4px 0'>" + esc(st.note) + "</div>" : "") +
        (st.rows.length ? "<table><thead><tr><th><input type='checkbox' data-all aria-label='Tick all'></th>" +
          st.heads.map((h, i) => "<th class='" + (i ? "n" : "") + "'>" + esc(h) + "</th>").join("") + "</tr></thead><tbody>" +
          st.rows.map((r) => "<tr><td><input type='checkbox' data-k='" + r.i + "'" + (r.on ? " checked" : "") + " aria-label='Take off " + esc(r.name) + "'></td>" +
            "<td><input type='text' data-g='" + r.i + "' value='" + esc(r.name) + "' aria-label='Name'></td>" +
            r.cols.map((c) => "<td class='n'>" + esc(c) + "</td>").join("") + "</tr>").join("") + "</tbody></table>" : "");
      const all = body.querySelector("[data-all]");
      if (all) all.onchange = (e) => allTick(body, e.target.checked);
    };
    top.querySelector("[data-a=find]").onclick = () => {
      const kind = top.querySelector("[data-x=kind]").value;
      run(async () => {
        say(kind === "legend" ? "Counting the legends' symbols on every sheet… " + HOLD
          : "Reading sheet " + (curPage() + 1) + "…");
        await paint();
        await send();
        const r = await step("auto_trade", { page: curPage(), kind });
        Object.assign(st, { rows: r.rows, heads: r.heads, kind, note: r.note });
        draw();
        say(r.rows.length ? "Tick what to take off, rename where you like, then add." : (r.note || "Nothing found on this sheet."));
      });
    };
    top.querySelector("[data-a=add]").onclick = () => run(async () => {
      const picks = [...body.querySelectorAll("input[data-k]:checked")].map((c) => ({ i: Number(c.dataset.k),
        name: body.querySelector("input[data-g='" + c.dataset.k + "']").value.trim() }));
      if (!picks.length) return say("Tick at least one to add.", true);
      say("Adding…"); await paint();
      const got = await write("auto_trade_add", { kind: st.kind, picks });
      st.rows = []; st.heads = []; st.note = ""; draw();
      return say("Added " + got.added + " measurement" + (got.added === 1 ? "" : "s") + " to the takeoff.");
    });
    draw();
  }

  // ---- AI Takeoff ----------------------------------------------------------------------
  // Dec 29: what it found is shown before anything is drawn, with its
  // questions about spaces it isn't sure of; each sheet's rooms, walls and
  // counts are written as their own step and can be taken off again; a
  // second pass lists where two ways of working it out disagree; and the
  // measuring rules are shown and can be changed (app/webapi_auto_ask.py).
  // the job's measurement standard, kept with the browser's takeoff (gap 31)
  function stdNow() {
    return window.QSTakeoff && window.QSTakeoff.standard ? window.QSTakeoff.standard() : "none";
  }

  function aiTab(body, top, hint) {
    const st = keepState.ai || (keepState.ai = { rows: [], summary: "", queue: null, view: "sheets", scans: 0,
      plan: null, questions: [], held: "", steps: [], second: null, rules: null, first: true });
    // questions on or off (gap 8 extras, Dec 30), kept on this device
    if (st.ask === undefined) { try { st.ask = localStorage.getItem("qs-ai-ask") !== "0"; } catch (e) { st.ask = true; } }
    hint.textContent = "Reads the whole set: each sheet's number, discipline and scale, then the right takeoff on each - rooms, walls, " +
      "pipe, ducts, devices, steel, schedules. No language model and nothing leaves this device.";
    const wo = wallOpts();
    const box1 = (k, label, tip) => "<label title='" + esc(tip) + "'><input type='checkbox' data-o='" + k + "'" + (wo[k] ? " checked" : "") + ">" + esc(label) + "</label>";
    top.innerHTML = "<button class='go' data-a='read'>1. Read the set</button><button data-a='run' disabled>2. Take off the ticked sheets</button>" +
      "<button data-a='review'>3. Review</button><button data-a='second' title='Work the quantities out a second way and list where the two disagree'>Double-check</button>" +
      "<button data-a='rules'>Measuring rules</button>" +
      "<button data-a='jobs' title='Pick the AI jobs and run them one after another, each with its own stop rules, ending with a review'>Run as a queue</button>" +
      "<label class='note' style='margin-left:6px'><input type='checkbox' data-a='first'" + (st.first ? " checked" : "") + "> Show what it found before drawing</label>" +
      "<label class='note' style='margin-left:6px'><input type='checkbox' data-a='ask'" + (st.ask ? " checked" : "") + "> Ask about spaces it isn't sure of</label>" +
      "<div class='wallopts' style='flex-basis:100%;display:flex;flex-wrap:wrap;gap:6px 12px;align-items:center'>" +
      "<label title='Used where the drawings give no wall height; 0 for none'>Default wall height <input type='number' data-o='height' min='0' max='40' step='0.5' value='" +
      (Number(wo.height) || 0) + "' style='width:64px' aria-label='Default wall height in feet'> ft</label>" + existingSelect(wo.existing) +
      box1("paint_faces", "Painting (each face)", "A line on each face of every wall, at the wall height") +
      box1("windows", "Windows with no tag", "Count windows drawn in the walls even with no tag") +
      box1("net", "Net wall area", "Wall area less the doors and windows in each wall") +
      box1("uno", "\"Unless noted\" type", "Untagged walls take the type a general note gives") +
      box1("rcp", "Ceilings off the RCP", "Ceiling outlines by type and room heights from the reflected ceiling plan") +
      box1("symbols", "Symbols with no legend", "On trade plans with no legend, count the symbols drawn again and again, all in review") + "</div>";
    const keepOpts = () => {
      const o = wallOpts();
      const h = Number(top.querySelector("[data-o=height]").value) || 0;
      o.height = h >= 3 && h <= 40 ? h : 0;
      o.existing = top.querySelector("[data-x=existing]").value;
      for (const c of top.querySelectorAll("input[type=checkbox][data-o]")) o[c.dataset.o] = c.checked;
      saveWallOpts(o);
      return o;
    };
    for (const e of top.querySelectorAll(".wallopts input, .wallopts select")) e.onchange = keepOpts;
    const qPic = (q) => {
      if (!q.img) return "";
      const pts = (q.outline || []).map((p) => p[0] + "," + p[1]).join(" ");
      return "<div style='position:relative;display:inline-block;max-width:100%'><img alt='The space on " + esc(q.sheet) + "' src='data:image/png;base64," + q.img +
        "' style='max-width:260px;display:block'>" + (pts ? "<svg style='position:absolute;left:0;top:0;width:100%;height:100%;pointer-events:none' viewBox='0 0 " +
        "1 1' preserveAspectRatio='none' data-pts='" + esc(pts) + "'></svg>" : "") + "</div>";
    };
    // the AI job queue (gaps 41, 37): which jobs and their stop rules are
    // kept on this device; a stop rule waits for an answer on the page
    const keepJobs = () => {
      const cfg = {};
      for (const j of st.jobs || []) cfg[j.id] = { on: j.on, limit: j.limit, stop_missing: j.stop_missing };
      try { localStorage.setItem("qs-ai-jobs", JSON.stringify(cfg)); } catch (e) { /* this page only */ }
      return cfg;
    };
    const jobCfg = () => { try { return JSON.parse(localStorage.getItem("qs-ai-jobs") || "null") || {}; } catch (e) { return {}; } };
    const askStop = (s) => new Promise((resolve) => { st.stop = Object.assign({}, s, { resolve }); draw(); say("Stopped to ask: " + s.why, true); });
    const runJobs = async () => {
      const pages = st.jobPages || [];
      const lines = ["AI job queue:"];
      let halted = null, drew = false;
      const todo = st.jobs.filter((j) => j.on && j.id !== "review");
      for (const [k, j] of todo.entries()) {
        if (j.missing) {
          const choice = j.stop_missing ? await askStop(j.missing) : "skip";
          lines.push("  - " + j.title + ": skipped (no sheets for it)" + (j.stop_missing ? " - you chose to " + choice : ""));
          if (choice === "stop") { halted = j.missing.why; break; }
          continue;
        }
        say("Queue " + (k + 1) + " of " + (todo.length + 1) + ": " + j.title + "… " + HOLD); await paint();
        const got = await write("auto_ai_run", { pages, standard: stdNow(), job: j.id, limit: j.limit });
        drew = true;
        lines.push("  - " + j.title + ": " + got.added + " measurement" + (got.added === 1 ? "" : "s") + " on " + j.sheets.length + " sheet" + (j.sheets.length === 1 ? "" : "s"));
        for (const s of got.stops || []) {
          const choice = await askStop(s);
          lines.push("      stopped to ask: " + s.why + " - you chose to " + choice);
          if (choice === "stop") { halted = s.why; break; }
        }
        if (halted) break;
      }
      if (!halted && drew) {
        say("Queue: Review takeoff (the second pass)… " + HOLD); await paint();
        st.second = await step("auto_ai_second", {});
        lines.push("  - Review takeoff: " + st.second.agree + " agree, " + st.second.differ.length + " to check");
      }
      if (halted) lines.push("The queue stopped: " + halted);
      st.jobReport = lines.join("\n");
      draw();
      return say(halted ? "The queue stopped. " + halted : "Queue done: each job drawn as its own step, then reviewed.");
    };
    const draw = () => {
      top.querySelector("[data-a=run]").disabled = !st.rows.some((r) => r.engines.length);
      let h = "";
      if (st.view === "plan" && st.plan) {
        h += "<div class='top' style='padding:6px 0'><b>Nothing is drawn yet.</b> <button class='go' data-a='draw'>Draw the ticked items</button>" +
          "<button data-a='nodraw'>Draw nothing</button></div>" +
          "<div class='note'>Untick anything you don't want drawn. Each row is written as its own step, which you can take off again; everything stays dashed and out of the totals until you accept it.</div>" +
          "<div class='note'>This list is the rehearsal: nothing is drawn until you press Draw the ticked items. No AI language model is used; it all runs on this device.</div>" +
          (st.held ? "<div class='warnbox'>" + esc(st.held) + " Your own measurements are never drawn over.</div>" : "") +
          "<table><thead><tr><th><input type='checkbox' data-pall checked aria-label='Tick all'></th><th>Sheet</th><th>What</th><th>Found</th></tr></thead><tbody>" +
          st.plan.map((r, i) => "<tr><td><input type='checkbox' data-p='" + i + "' checked aria-label='Draw " + esc(r.title + " on " + r.sheet) + "'></td><td>" + esc(r.sheet) +
            "</td><td>" + esc(r.title) + "</td><td>" + esc(r.what) + "</td></tr>").join("") + "</tbody></table>";
        if (st.questions.length && st.ask) {
          h += "<h3 style='margin:12px 0 4px;font-size:15px'>" + st.questions.length + " space" + (st.questions.length === 1 ? "" : "s") + " it isn't sure of</h3>" +
            "<div class='note'>Answer here before it draws. A space you keep can be reshaped afterwards with Edit.</div>" +
            "<div class='top' style='padding:4px 0'><button data-a='qkeep'>Add all the rest</button><button data-a='qskip'>Skip all the rest</button></div>" +
            st.questions.map((q, i) => "<div style='display:flex;gap:10px;align-items:flex-start;border-top:1px solid #dfe7e5;padding:8px 0;flex-wrap:wrap'>" + qPic(q) +
              "<div style='flex:1;min-width:200px'><b>" + esc(q.sheet) + ": " + esc(q.group || "a space") + "</b>" +
              (q.value != null ? " " + num(q.value, 0) + " " + esc(q.unit) : "") + "<div class='note'>" + esc(q.why) +
              (q.cost ? " <b>Possible cost $" + num(q.cost, 0) + "</b> in your estimate." : "") + "</div>" +
              "<select data-qa='" + i + "' aria-label='Answer for " + esc(q.group || "this space") + "'><option value=''>Keep (to review)</option><option value='name'>Name it</option>" +
              "<option value='edit'>Keep, I'll fix the outline</option><option value='skip'>Skip</option></select> " +
              "<input data-qn='" + i + "' placeholder='Name (e.g. STORAGE 104)' aria-label='Name for this space' style='width:180px'></div></div>").join("");
        }
      } else if (st.view === "second" && st.second) {
        const s2 = st.second;
        h += "<div class='top' style='padding:6px 0'><b>Second pass: " + s2.agree + " agree, " + s2.differ.length + " to check</b>" +
          (s2.differ.length ? "<button data-a='csv'>Save the list (CSV)</button>" : "") + "<button data-a='sheets'>Back to the sheets</button></div>" +
          "<div class='note'>Rooms traced again from a picture of each sheet, tags against the schedule's QTY column, walls against the rooms, pipe against the stations. " +
          "Each disagreement is in the review list (3.) as a question, and the list can go out as RFIs.</div>" +
          (s2.error ? "<div class='warnbox'>The rooms couldn't be traced a second time: " + esc(s2.error) + "</div>" : "") +
          (s2.differ.length ? "<table><thead><tr><th>Sheet</th><th>Item</th><th class='n'>First</th><th class='n'>Second</th><th>Question</th></tr></thead><tbody>" +
            s2.differ.map((d) => "<tr><td>" + esc(d.sheet) + "</td><td>" + esc(d.item) + "</td><td class='n'>" + (d.a != null ? num(d.a, 0) : "-") +
              "</td><td class='n'>" + (d.b != null ? num(d.b, 0) : "-") + "</td><td>" + esc(d.question) +
                (d.cost ? " <b>Possible cost $" + num(d.cost, 0) + "</b>" : "") +
                (d.quote ? "<div class='note'>On the sheet: " + esc(d.quote) + "</div>" : "") + "</td></tr>").join("") + "</tbody></table>" : "");
      } else if (st.view === "jobs" && st.jobs) {
        h += "<div class='top' style='padding:6px 0'><b>AI jobs, run one after another</b><button class='go' data-a='qrun'>Run the queue</button>" +
          "<button data-a='sheets'>Back to the sheets</button></div>" +
          "<div class='note'>Each job is drawn as its own step and ends with Review takeoff (the second pass). A job stops to ask when the set has no sheets for it, or when a check figure is more than its limit off.</div>" +
          (st.stop ? "<div class='warnbox qstop'><b>Stopped to ask:</b> " + esc(st.stop.why) + "<div style='margin-top:6px'>" +
            (st.stop.kind === "missing" ? "<button data-a='jskip'>Skip this job</button>" : "<button data-a='jgo'>Carry on</button>") +
            "<button data-a='jhalt'>Stop the queue</button></div></div>" : "") +
          "<table><thead><tr><th>Run</th><th>Job</th><th>Sheets</th><th>Stop if no sheets</th><th class='n'>Stop if off by</th></tr></thead><tbody>" +
          st.jobs.map((j, i) => "<tr><td><input type='checkbox' data-j='" + i + "'" + (j.on ? " checked" : "") + (j.id === "review" ? " disabled" : "") +
            " aria-label='Run " + esc(j.title) + "'></td><td><b>" + esc(j.title) + "</b><div class='note'>" + esc(j.text) + "</div></td><td>" +
            esc(j.id === "review" ? "everything the queue drew" : (j.sheets.slice(0, 6).join(", ") || "none in this set")) + "</td><td>" +
            (j.id === "review" ? "" : "<input type='checkbox' data-jm='" + i + "'" + (j.stop_missing ? " checked" : "") + " aria-label='Stop " + esc(j.title) + " if it has no sheets'>") +
            "</td><td class='n'>" + (j.id === "review" ? "" : "<input type='number' data-jl='" + i + "' min='1' max='100' step='1' value='" + num(j.limit, 0) +
            "' style='width:56px' aria-label='Stop " + esc(j.title) + " when a check is off by more than this %'> %") + "</td></tr>").join("") + "</tbody></table>" +
          (st.jobReport ? "<pre style='white-space:pre-wrap'>" + esc(st.jobReport) + "</pre>" : "");
      } else if (st.view === "rules" && st.rules) {
        const sd = st.stds.find((x) => x.id === st.std) || st.stds[0];
        h += "<div class='top' style='padding:6px 0'><b>Measuring rules</b><button data-a='sheets'>Back to the sheets</button></div>" +
          "<div><label>Measurement standard for this job <select data-std='1' aria-label='Measurement standard for this job'>" +
            st.stds.map((x) => "<option value='" + esc(x.id) + "'" + (x.id === st.std ? " selected" : "") + ">" + esc(x.name) +
              (x.partial ? " - partial" : "") + "</option>").join("") + "</select></label></div>" +
          (sd ? "<div class='note std-text'>" + sd.lines.map(esc).join("<br>") + "</div>" : "") +
          "<div class='note'>AI Takeoff measures by these rules, and each line it makes says the rule it used. A rule with a choice applies from the next run.</div>" +
          "<table><tbody>" + st.rules.map((r, i) => "<tr><td><b>" + esc(r.title) + "</b></td><td>" + (r.choices.length ?
            "<select data-r='" + i + "' aria-label='" + esc(r.title) + "'>" + r.choices.map((c, k) => "<option value='" + k + "'" +
              (c.value === r.current ? " selected" : "") + ">" + esc(c.text) + "</option>").join("") + "</select>" : esc(r.text)) + "</td></tr>").join("") +
          "</tbody></table>";
      } else if (st.view === "review" && st.queue) {
        const q = st.queue;
        h += "<div class='top' style='padding:6px 0'><b>" + q.length + " waiting for review</b>" +
          "<button class='go' data-a='decide'" + (q.length ? "" : " disabled") + ">Apply these decisions</button>" +
          "<button data-a='acc'>Accept all that have a quantity</button><button data-a='sheets'>Back to the sheets</button></div>" +
          "<div class='note'>Least sure first. An item in review is in no total until it is accepted. Deny takes it off.</div>" +
          (q.length ? "<table><thead><tr><th>Decision</th><th>Item</th><th class='n'>Quantity</th><th class='n hide-s'>Score</th><th></th></tr></thead><tbody>" +
          q.map((e, i) => "<tr><td><select data-d='" + i + "' aria-label='Decision for " + esc(e.name) + "'><option value=''>leave</option><option value='a'>Accept</option><option value='d'>Deny</option></select></td>" +
            "<td>" + esc(e.name) + "<div class='note'>" + esc((e.sheet || (e.page != null ? "page " + (e.page + 1) : "")) + (e.why ? " - " + e.why : "")) + "</div></td>" +
            "<td class='n'>" + (e.qty != null ? num(e.qty, e.kind === "count" ? 0 : 1) + " " + esc(e.unit)
              : "<input type='number' data-q='" + i + "' step='any' min='0' style='width:84px' aria-label='Quantity for " + esc(e.name) + "' placeholder='qty'> " + esc(e.unit)) + "</td>" +
            "<td class='n hide-s'>" + (e.score != null ? e.score : "") + "</td>" +
            "<td>" + (e.rect && e.page != null ? "<button data-go='" + i + "'>Show</button>" : "") + "</td></tr>").join("") + "</tbody></table>" : "");
      } else {
        if (st.scans) h += "<div class='warnbox'>" + st.scans + " sheet" + (st.scans === 1 ? " is a scan" : "s are scans") +
          " with no words to read. Run Make Searchable (OCR) on the PDF first, then read the set again; a scanned sheet's lines are still measured by hand.</div>";
        if (st.summary) h += "<pre>" + esc(st.summary) + "</pre>";
        if (st.steps.length) {
          h += "<div class='note'>Drawn as separate steps - take any one off again:</div><table><tbody>" +
            st.steps.map((x, i) => "<tr><td>" + esc(x.label) + "</td><td><button data-u='" + i + "'>Take off</button></td></tr>").join("") + "</tbody></table>";
        }
        if (st.rows.length) {
          h += "<table><thead><tr><th><input type='checkbox' data-all aria-label='Tick all' checked></th><th>Sheet</th><th class='hide-s'>Title</th>" +
            "<th class='hide-s'>Discipline</th><th>Scale</th><th>What is taken off</th></tr></thead><tbody>" +
            st.rows.map((r, i) => "<tr><td><input type='checkbox' data-k='" + i + "'" + (r.engines.length ? " checked" : " disabled") +
              " aria-label='Take off page " + (r.page + 1) + "'></td><td><button data-go='" + i + "'>" + esc(r.number || String(r.page + 1)) + "</button></td>" +
              "<td class='hide-s'>" + esc(r.title) + "</td><td class='hide-s'>" + esc(r.discipline) + "</td><td>" + esc(r.scale || "-") + "</td>" +
              "<td>" + esc(r.what || "") + (r.note ? "<div class='note'>" + esc(r.note) + "</div>" : "") + "</td></tr>").join("") + "</tbody></table>";
        }
      }
      body.innerHTML = h;
      // the outline over each question's picture, in the picture's pixels
      for (const sv of body.querySelectorAll("svg[data-pts]")) {
        const img = sv.previousElementSibling;
        const fit = () => {
          const w = img.naturalWidth || 1, hh = img.naturalHeight || 1;
          sv.setAttribute("viewBox", "0 0 " + w + " " + hh);
          sv.innerHTML = "<polygon points='" + sv.dataset.pts + "' fill='rgba(26,115,217,.18)' stroke='#1a73d9' stroke-width='3' stroke-dasharray='8 5'/>";
        };
        if (img.complete) fit(); else img.onload = fit;
      }
      const all = body.querySelector("[data-all]");
      if (all) all.onchange = (e) => allTick(body, e.target.checked);
      const pall = body.querySelector("[data-pall]");
      if (pall) pall.onchange = (e) => { for (const c of body.querySelectorAll("input[data-p]")) c.checked = e.target.checked; };
      for (const b of body.querySelectorAll("[data-go]")) {
        b.onclick = () => {
          const i = Number(b.dataset.go);
          if (st.view === "review") show(st.queue[i].page, st.queue[i].rect); else show(st.rows[i].page, null);
        };
      }
      for (const b of body.querySelectorAll("[data-u]")) {
        b.onclick = () => run(async () => {
          const x = st.steps[Number(b.dataset.u)];
          say("Taking " + x.label + " off…"); await paint();
          const got = await write("auto_ai_undo_step", { key: x.key });
          st.steps = st.steps.filter((y) => y !== x);
          draw();
          return say(got.removed + " taken off (anything you accepted since stays).");
        });
      }
      for (const c of body.querySelectorAll("input[data-j]")) c.onchange = () => { st.jobs[Number(c.dataset.j)].on = c.checked; keepJobs(); };
      for (const c of body.querySelectorAll("input[data-jm]")) c.onchange = () => { st.jobs[Number(c.dataset.jm)].stop_missing = c.checked; keepJobs(); };
      for (const c of body.querySelectorAll("input[data-jl]")) c.onchange = () => {
        const v = Math.min(100, Math.max(1, Number(c.value) || 15));
        st.jobs[Number(c.dataset.jl)].limit = v; c.value = v; keepJobs();
      };
      const stdSel = body.querySelector("select[data-std]");
      if (stdSel) stdSel.onchange = () => {
        st.std = stdSel.value;
        if (window.QSTakeoff && window.QSTakeoff.setStandard) window.QSTakeoff.setStandard(st.std);
        draw();
        const sd = st.stds.find((x) => x.id === st.std);
        say("Saved with this job: " + (sd ? sd.name.split(" (")[0] : st.std) + ".");
      };
      for (const sel of body.querySelectorAll("select[data-r]")) {
        sel.onchange = () => run(async () => {
          const r = st.rules[Number(sel.dataset.r)], c = r.choices[Number(sel.value)];
          await engine();
          const got = await window.QSPy.call("auto_ai_rule_set", { rule: r.id, value: c.value });
          r.current = c.value;
          return say("Saved. Next run: " + got.text + ".");
        });
      }
      const setRest = (v) => { for (const sel of body.querySelectorAll("select[data-qa]")) if (!sel.dataset.set) sel.value = v; };
      for (const sel of body.querySelectorAll("select[data-qa]")) sel.onchange = () => { sel.dataset.set = "1"; };
      const on = (a, fn) => { const b = body.querySelector("[data-a=" + a + "]"); if (b) b.onclick = fn; };
      const answerStop = (choice) => { const s = st.stop; st.stop = null; draw(); if (s) s.resolve(choice); };
      on("jgo", () => answerStop("continue"));
      on("jskip", () => answerStop("skip"));
      on("jhalt", () => answerStop("stop"));
      on("qrun", () => run(runJobs));
      on("sheets", () => { st.view = "sheets"; draw(); });
      on("nodraw", () => { st.view = "sheets"; st.plan = null; draw(); say("Nothing was drawn; the drawing is as it was."); });
      on("qkeep", () => setRest(""));
      on("qskip", () => setRest("skip"));
      on("csv", () => {
        const cell = (v) => '"' + String(v == null ? "" : v).replace(/"/g, '""') + '"';
        const lines = [["Sheet", "Item", "First pass", "How", "Second pass", "How", "Unit", "Question", "On the sheet", "Possible cost"].map(cell).join(",")].concat(
          st.second.differ.map((d) => [d.sheet, d.item, d.a, d.a_from, d.b, d.b_from, d.unit, d.question, d.quote, d.cost ? d.cost.toFixed(0) : ""].map(cell).join(",")));
        const url = URL.createObjectURL(new Blob([lines.join("\r\n")], { type: "text/csv" }));
        const link = document.createElement("a");
        link.href = url; link.download = "Two-pass check.csv";
        document.body.appendChild(link); link.click(); link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 5000);
      });
      on("draw", () => run(async () => {
        const chosen = [...body.querySelectorAll("input[data-p]:checked")].map((c) => st.plan[Number(c.dataset.p)].key);
        const answers = [];
        for (const sel of body.querySelectorAll("select[data-qa]")) {
          const i = Number(sel.dataset.qa), name = (body.querySelector("input[data-qn='" + i + "']") || {}).value || "";
          let a = sel.value || "keep";
          if (a === "name" && !name.trim()) return say("Type a name for " + (st.questions[i].group || "the space") + ", or pick another answer.", true);
          if (a === "keep" && name.trim()) a = "name";
          answers.push({ i, answer: a, name });
        }
        say("Drawing…"); await paint();
        const got = await write("auto_ai_draw", { chosen, answers });
        st.summary = got.summary; st.steps = got.steps || []; st.view = "sheets"; st.plan = null; st.queue = null;
        draw();
        return say(got.added + " measurement" + (got.added === 1 ? "" : "s") + " added in " + st.steps.length + " step" + (st.steps.length === 1 ? "" : "s") +
          (got.skipped ? ", " + got.skipped + " space" + (got.skipped === 1 ? "" : "s") + " skipped" : "") +
          (got.held ? ", " + got.held + " left off your own takeoff" : "") +
          (got.waiting ? ". " + got.waiting + " wait for review: press 3." : "."));
      }));
      on("acc", () => { for (const s of body.querySelectorAll("select[data-d]")) if (st.queue[Number(s.dataset.d)].qty != null) s.value = "a"; });
      on("decide", () => run(async () => {
        const decisions = [];
        for (const s of body.querySelectorAll("select[data-d]")) {
          if (!s.value) continue;
          const i = Number(s.dataset.d), e = st.queue[i];
          const d = { i: e.i, key: e.key, accept: s.value === "a" };
          const q = body.querySelector("input[data-q='" + i + "']");
          if (q && q.value) d.qty = Number(q.value);
          decisions.push(d);
        }
        if (!decisions.length) return say("Pick Accept or Deny on at least one line.", true);
        say("Applying…"); await paint();
        const got = await write("auto_ai_decide", { decisions });
        await send();
        st.queue = (await step("auto_ai_queue", {})).rows;
        draw();
        return say(got.accepted + " accepted, " + got.denied + " denied" +
          (got.skipped ? ", " + got.skipped + " left as they were (one with no quantity needs one typed before it can be accepted)" : "") +
          ". " + got.left + " still waiting.");
      }));
    };
    top.querySelector("[data-a=first]").onchange = (e) => { st.first = e.target.checked; };
    top.querySelector("[data-a=ask]").onchange = (e) => {
      st.ask = e.target.checked;
      try { localStorage.setItem("qs-ai-ask", st.ask ? "1" : "0"); } catch (err) { /* this page only */ }
      draw();
    };
    top.querySelector("[data-a=read]").onclick = () => run(async () => {
      say("Reading every sheet's title block… " + HOLD); await paint();
      await send();
      const r = await step("auto_ai_read", {});
      st.rows = r.rows; st.scans = r.scans; st.summary = ""; st.view = "sheets"; st.steps = [];
      draw();
      const n = r.rows.filter((x) => x.engines.length).length;
      say(r.rows.length + " sheet" + (r.rows.length === 1 ? "" : "s") + " read; " + n + " can be taken off. Untick any you don't want, then press 2.");
    });
    top.querySelector("[data-a=run]").onclick = () => run(async () => {
      const pages = [...body.querySelectorAll("input[data-k]:checked")].map((c) => st.rows[Number(c.dataset.k)].page);
      if (!pages.length) return say("Tick at least one sheet to take off.", true);
      say("Taking off " + pages.length + " sheet" + (pages.length === 1 ? "" : "s") + "… " + HOLD); await paint();
      await send();
      await step("auto_wall_options", { options: keepOpts() });
      if (st.first) {
        const got = await step("auto_ai_plan", { pages, standard: stdNow() });
        st.plan = got.plan; st.questions = got.questions || []; st.held = got.held || ""; st.view = "plan";
        draw();
        return say("Found in " + Math.round(got.seconds) + " s. Nothing is drawn yet: untick what you don't want" +
          (st.questions.length && st.ask ? ", answer the questions" : "") + ", then Draw the ticked items.");
      }
      const got = await write("auto_ai_run", { pages, standard: stdNow() });
      st.summary = got.summary; st.view = "sheets"; st.queue = null; st.steps = [];
      draw();
      return say((got.stopped ? "Stopped early - " : "Done in " + Math.round(got.seconds) + " s - ") + got.added + " measurement" + (got.added === 1 ? "" : "s") + " added" +
        (got.repeats ? " (" + got.repeats + " already on the drawing left out)" : "") +
        (got.waiting ? ". " + got.waiting + " wait for review: press 3." : "."));
    });
    top.querySelector("[data-a=review]").onclick = () => run(async () => {
      say("Reading what waits for review…"); await paint();
      await send();
      st.queue = (await step("auto_ai_queue", {})).rows;
      st.view = "review";
      draw();
      say(st.queue.length ? "" : "Nothing is waiting for review.");
    });
    top.querySelector("[data-a=second]").onclick = () => run(async () => {
      say("Second pass: tracing the rooms again from a picture of each sheet… " + HOLD); await paint();
      await send();
      st.second = await step("auto_ai_second", {});
      st.view = "second";
      draw();
      say(st.second.agree + " agree, " + st.second.differ.length + " to check" + (st.second.added ? "; " + st.second.added + " added to the review list." : "."));
    });
    top.querySelector("[data-a=jobs]").onclick = () => run(async () => {
      const pages = [...body.querySelectorAll("input[data-k]:checked")].map((c) => st.rows[Number(c.dataset.k)].page);
      if (!st.rows.length) return say("Press 1. Read the set first.", true);
      if (!pages.length) return say("Tick at least one sheet to take off.", true);
      await send();
      await step("auto_wall_options", { options: keepOpts() });
      const got = await step("auto_ai_jobs", { pages, cfg: jobCfg() });
      st.jobs = got.jobs; st.jobPages = pages; st.jobReport = ""; st.stop = null; st.view = "jobs";
      draw();
      say("Tick the jobs to run and set when each stops to ask, then Run the queue.");
    });
    top.querySelector("[data-a=rules]").onclick = () => run(async () => {
      await engine();
      const got = await step("auto_ai_rules", { standard: stdNow() });
      st.rules = got.rules;
      st.stds = got.standards || [];
      st.std = got.standard || "none";
      if (st.std !== stdNow() && window.QSTakeoff && window.QSTakeoff.setStandard) window.QSTakeoff.setStandard(st.std);
      st.view = "rules";
      draw();
    });
    draw();
  }

  // Find Similar: one room or wall measured on this sheet, and the ones like it
  function similarTab(body, top, hint) {
    const st = keepState.similar || (keepState.similar = { items: [], rows: [], page: null, pick: null });
    hint.textContent = "Measure one room or one wall first (or take one off on Rooms & Walls). Pick it here and the rooms with the same name " +
      "or size and shape, or the walls of the same type or thickness, are listed under its name, so they get its price. Already measured ones are left out.";
    top.innerHTML = "<button data-a='load'>This sheet's measurements</button><select data-x='pick' aria-label='Measurement to match' style='max-width:260px'></select>" +
      "<button class='go' data-a='find' disabled>Find similar</button><button data-a='add' disabled>Add ticked to takeoff</button>";
    const pick = top.querySelector("[data-x=pick]");
    const draw = () => {
      pick.innerHTML = st.items.length ? st.items.map((r) => "<option value='" + r.i + "'" + (r.i === st.pick ? " selected" : "") + ">" +
        esc(r.group) + " - " + num(r.value, 1) + " " + esc(r.unit) + "</option>").join("") : "<option value=''>(none yet)</option>";
      top.querySelector("[data-a=find]").disabled = !st.items.length;
      top.querySelector("[data-a=add]").disabled = !st.rows.length;
      if (!st.rows.length) { body.innerHTML = ""; return; }
      body.innerHTML = "<table><thead><tr><th><input type='checkbox' data-all aria-label='Tick all'></th><th>Item name</th>" +
        "<th class='n'>Quantity</th><th class='n'>Sure</th><th class='hide-s'>Why</th><th></th></tr></thead><tbody>" +
        st.rows.map((r, i) => "<tr><td><input type='checkbox' data-k='" + i + "'" + (r.conf >= 0.8 ? " checked" : "") + " aria-label='Add this one'></td>" +
          "<td>" + esc(r.group) + "</td><td class='n'>" + num(r.value, 1) + " " + esc(r.unit) + "</td>" +
          "<td class='n'>" + Math.round(r.conf * 100) + "%</td><td class='hide-s'>" + esc(r.why || "") + "</td>" +
          "<td>" + (r.rect ? "<button data-go='" + i + "'>Show</button>" : "") + "</td></tr>").join("") + "</tbody></table>";
      body.querySelector("[data-all]").onchange = (e) => allTick(body, e.target.checked);
      for (const b of body.querySelectorAll("[data-go]")) b.onclick = () => show(st.page, st.rows[Number(b.dataset.go)].rect);
    };
    pick.onchange = () => { st.pick = Number(pick.value); };
    top.querySelector("[data-a=load]").onclick = () => run(async () => {
      say("Reading sheet " + (curPage() + 1) + "'s measurements…"); await paint();
      await send();
      st.items = (await step("auto_similar_items", { page: curPage() })).rows;
      st.page = curPage(); st.rows = [];
      st.pick = st.items.length ? st.items[st.items.length - 1].i : null;
      draw();
      return say(st.items.length ? "Pick the room or wall to match, then Find similar." :
        "No rooms (areas) or walls (lengths) measured on this sheet yet: measure one first.", !st.items.length);
    });
    top.querySelector("[data-a=find]").onclick = () => run(async () => {
      if (st.page !== curPage()) return say("Go back to sheet " + (st.page + 1) + ", or read this sheet's measurements again.", true);
      say("Looking for ones like it… (a large sheet can take a minute or two)"); await paint();
      await send();
      const r = await step("auto_similar", { page: st.page, i: Number(pick.value) });
      st.rows = r.rows;
      draw();
      if (r.none) return say(r.none);
      return say(r.rows.length + " like it on sheet " + (st.page + 1) + " in " + r.seconds + " s. Untick any that aren't.");
    });
    top.querySelector("[data-a=add]").onclick = () => run(async () => {
      const picks = [...body.querySelectorAll("input[data-k]:checked")].map((c) => ({ id: st.rows[Number(c.dataset.k)].id }));
      if (!picks.length) return say("Tick at least one to add.", true);
      say("Adding…"); await paint();
      const got = await write("auto_similar_add", { picks });
      st.rows = []; st.items = []; draw();
      return say("Added " + got.added + " under the same item.");
    });
    draw();
  }

  // ---- the window ----------------------------------------------------------------------
  const DRAW = { scale: scaleTab, count: countTab, rooms: roomsTab, similar: similarTab, trade: tradeTab, ai: aiTab };

  function foot() {
    const f = box && box.querySelector(".foot");
    if (!f) return;
    f.innerHTML = "<span>Runs on this device; nothing is uploaded. In the desktop app only: Count Several Symbols in one run, Check Takeoff, " +
      "Trade Takeoff's civil, finishes, roofing, rebar and earthwork tabs, takeoff zones, and reading scanned sheets without Make Searchable first.</span>" +
      (undoBytes ? "<button data-a='undo' title='Puts the PDF back as it was before the last automatic takeoff was added'>Undo the last add</button>" : "");
    const u = f.querySelector("[data-a=undo]");
    if (u) {
      u.onclick = () => run(async () => {
        say("Taking the last add off again…"); await paint();
        const b = undoBytes;
        undoBytes = null;
        await swap(b);
        foot();
        say("The last add was taken off again.");
      });
    }
  }

  function showTab(t) {
    tab = t;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.classList.toggle("on", b.dataset.t === t);
    // fresh boxes, so a list still loading for the last tab can't land here
    for (const cls of ["body", "top", "hint"]) {
      const old = box.querySelector("." + cls), fresh = old.cloneNode(false);
      old.replaceWith(fresh);
    }
    say("");
    return DRAW[t](box.querySelector(".body"), box.querySelector(".top"), box.querySelector(".hint"));
  }

  function close() {
    if (box) { box.remove(); box = null; }
    const b = document.getElementById("qsAutoBack");
    if (b) b.remove();
    for (const f of document.querySelectorAll(".qsAutoFlash,#qsAutoBar,#qsAutoDrag,.qsAutoTap")) f.remove();
    // what was added shows in the Takeoff column
    if (written && window.QSTakeoff && window.QSTakeoff.open) window.QSTakeoff.open();
    written = false;
  }

  function open(t) {
    if (!app().pdfDocument) return W().tell && W().tell("Open a PDF first.");
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsAuto";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Auto Takeoff");
    box.innerHTML = "<div class='box'><div class='tabs'>" + TABS.map((x) => "<button data-t='" + x[0] + "'>" + x[1] + "</button>").join("") +
      "<button class='x'>Close</button></div><div class='hint' style='padding-top:8px'></div><div class='top'></div><div class='msg' role='status'></div>" +
      "<div class='body'></div><div class='foot'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.onclick = () => showTab(b.dataset.t);
    foot();
    return showTab(t || tab);
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      const v = r.ok ? await r.json() : {};
      // only in the copy inside the iPhone, iPad and Android apps
      // (build_web_app.py --store-app): the takeoff engines are never in
      // the public web files
      if (!v.auto || !v.estimate || !(v.later || []).includes("opencv-python")) return;
    } catch (e) { return; }
    css();
    const tip = "Automatic takeoff on this device: Auto Scale, Count Symbol, rooms, walls and doors, Trade Takeoff and AI Takeoff";
    // another PDF opened: the last one's finds don't belong to it
    app().eventBus.on("documentloaded", () => {
      if (window.QSEdit && window.QSEdit.reloading) return;
      for (const k of Object.keys(keepState)) delete keepState[k];
      undoBytes = null;
    });
    // before Estimate on the website's toolbar
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebEstimate");
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebAuto")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebAuto"; b.textContent = "Auto Takeoff"; b.title = tip;
      b.addEventListener("click", () => open());
      anchor.before(b);
    }
    // the >> menu, for the iPad (its top row has no room)
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsAutoMenu")) {
      const m = document.createElement("button");
      m.id = "qsAutoMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = tip;
      m.innerHTML = "<span>Auto Takeoff</span>";
      m.addEventListener("click", () => {
        const a = app();
        if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
        open();
      });
      // after Bid Prep, PDF Tools or Print, whichever is there: the same
      // place whichever of the tools gets its row in first
      const print = document.getElementById("qsBidPrepMenu") || document.getElementById("qsPdfMenu") ||
        document.getElementById("secondaryPrint");
      if (print && menu.contains(print)) print.after(m);
      else menu.insertBefore(m, menu.firstChild);
    }
    // the takeoff strip's copy (before Estimate's own)
    const a2 = document.getElementById("qsWebEstimate2");
    if (a2 && !document.getElementById("qsWebAuto2")) {
      const b2 = a2.cloneNode(false);
      b2.id = "qsWebAuto2"; b2.textContent = "Auto Takeoff"; b2.title = tip;
      b2.addEventListener("click", () => open());
      a2.before(b2);
    }
  }

  // Dec 29 (gaps 28 to 30): more tabs from web-parts.js (Alternates,
  // Symbol Letters, Bar Bending), drawn with the same helpers
  function addTab(key, label, draw) {
    if (!DRAW[key]) TABS.push([key, label]);
    DRAW[key] = draw;
  }
  const kit = { say, run, paint, send, step, write, esc, num, show, curPage, nPages, state: keepState };
  window.QSAuto = { open, showTab, close, state: () => keepState, addTab, kit };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 40), 0)).catch((e) => console.error("auto takeoff:", e));
  });
})();
