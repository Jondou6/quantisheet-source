// QuantiSheet on the web - Count Symbol (Dec 12; Smart Symbol Count Dec 28):
// the desktop's Count Symbol (app/symbolcount.py through
// app/webapi_count.py and web-py.js) on a computer, an iPad, an iPhone or
// an Android phone.
//
// Drag a box around one symbol (or tap one saved in the tray); every copy
// on this page, every page, or a box or polygon drawn on the sheet is
// found, turned to any angle and mirrored, and outlined on the drawing.
// A bar floats at the bottom: the Exact/Loose slider shows more or fewer
// (no new search), a tap on a copy leaves it out, Count puts them into the
// job as the desktop's own count marks, so the takeoff, the estimate and
// QuantiSheet on a computer count them the same way. The drawing is read
// on this device and never uploaded; the tray is kept on this device.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", TRAY = "qsSymbolTray", TRAY_MIN = 6;
  let box = null, busy = false, hits = [], ticks = new Set(), off = new Set(), sample = "",
    lim = { exact: 0.97, loose: 0.8 }, tol = 50, area = null, listOpen = false,
    last = { name: "", all: false };

  function W() { return window.QSWeb || {}; }
  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }

  function css() {
    if (document.getElementById("qsCountCss")) return;
    const s = document.createElement("style");
    s.id = "qsCountCss";
    s.textContent =
      // a bar over the bottom of the drawing, not a window over it
      "#qsCount{position:fixed;left:50%;bottom:14px;transform:translateX(-50%);z-index:200000;width:min(940px,98vw)}" +
      "#qsCount .box{background:#f6f7f8;border:1px solid #c8102e;border-radius:12px;max-height:70vh;display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 10px 34px rgba(0,0,0,.28)}" +
      "#qsCount .hd{display:flex;align-items:center;gap:8px;padding:8px 12px 4px;background:#fff;flex-wrap:wrap}#qsCount .hd b{font-size:16px}" +
      "#qsCount .hd .smp{width:34px;height:34px;object-fit:contain;border:1px solid #e5e7eb;border-radius:6px;background:#fff}" +
      "#qsCount button{height:34px;padding:0 12px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsCount button.main{background:#c8102e;border-color:#c8102e;color:#fff}#qsCount button:disabled{opacity:.45;cursor:default}" +
      "#qsCount .top{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:6px 12px}" +
      "#qsCount .sl{display:flex;align-items:center;gap:6px;font-size:13px;color:#5f6470}#qsCount .sl input{width:150px;accent-color:#c8102e}" +
      "#qsCount input[type=text],#qsCount select{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px;font:14px system-ui,sans-serif;background:#fff}" +
      "#qsCount input[type=text]{width:180px}#qsCount .x{margin-left:auto}" +
      "#qsCount .tray{display:flex;gap:6px;padding:2px 12px 6px;overflow-x:auto;-webkit-overflow-scrolling:touch}" +
      "#qsCount .chip{flex:0 0 auto;width:64px;height:56px;border:1px solid #d1d5db;border-radius:8px;background:#fff;padding:2px;font-size:10px;text-align:center;cursor:pointer;overflow:hidden}" +
      "#qsCount .chip img{width:100%;height:34px;object-fit:contain}#qsCount .chip.empty{color:#9aa0ab;border-style:dashed;cursor:default;display:flex;align-items:center;justify-content:center}" +
      "#qsCount .msg{padding:0 12px 6px;color:#5f6470;font-size:13px;min-height:18px}#qsCount .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsCount .body{flex:1;overflow:auto;padding:0 12px 12px;-webkit-overflow-scrolling:touch;max-height:34vh}#qsCount .body.shut{display:none}" +
      "#qsCount .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:8px}" +
      "#qsCount .hit{background:#fff;border:2px solid #e5e7eb;border-radius:10px;padding:6px;text-align:center;font-size:12px;cursor:pointer}" +
      "#qsCount .hit.on{border-color:#c8102e}#qsCount .hit.rv{background:#fff7e0}#qsCount .hit img{width:100%;height:64px;object-fit:contain;image-rendering:auto}" +
      // the outlines on the drawing
      ".qsSymHits{position:absolute;inset:0;z-index:40;pointer-events:none}" +
      ".qsSymHit{position:absolute;border:2px solid #c8102e;background:rgba(200,16,46,.14);border-radius:3px;pointer-events:auto;cursor:pointer;box-sizing:border-box}" +
      ".qsSymHit.off{border:2px dashed #777;background:repeating-linear-gradient(45deg,rgba(0,0,0,.08) 0 3px,transparent 3px 6px)}" +
      ".qsSymArea{position:absolute;inset:0;pointer-events:none;overflow:visible}" +
      "@media (max-width: 700px){#qsCount{bottom:0;width:100vw}#qsCount .box{border-radius:12px 12px 0 0;max-height:62vh}#qsCount .hd b{display:none}" +
      "#qsCount .hd{gap:6px;padding:6px 8px 2px}#qsCount .top,#qsCount .tray,#qsCount .msg{padding-left:8px;padding-right:8px}#qsCount input[type=text]{flex:1;width:auto;min-width:110px}#qsCount .sl input{width:120px}}" +
      "html body.qsTablet #qsWebCount{display:none!important}" +
      "@media (max-width: 1599px){html body:not(.qsPhone) #qsWebCount{display:none!important}}" +
      "@media (pointer: coarse){#qsCount button,#qsCount select,#qsCount input[type=text]{min-height:44px;font-size:15px}.qsSymHit{min-width:24px;min-height:24px}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (m) { m.textContent = t || ""; m.classList.toggle("warn", !!warn); } else if (W().tell) W().tell(t);
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    const btns = box ? Array.from(box.querySelectorAll("button")) : [];
    btns.forEach((b) => { b.dataset.was = b.disabled ? "1" : ""; b.disabled = true; });
    try { return await fn(); } catch (e) {
      console.error("count symbol:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally {
      busy = false;
      btns.forEach((b) => { b.disabled = b.dataset.was === "1"; });
      enable();
    }
  }

  async function jobBytes() {
    const app = window.PDFViewerApplication;
    if (!app.pdfDocument) throw new Error("Open a drawing first.");
    return window.QSJobs ? (await window.QSJobs.jobBytes(app)).bytes : await app.pdfDocument.saveDocument();
  }

  // the slider: 0 = Exact, 100 = Loose (app/symbolcount.py min_score)
  function minScore() { return lim.exact - (lim.exact - lim.loose) * Math.max(0, Math.min(100, tol)) / 100; }
  function shown() { const lo = minScore() - 1e-9; return hits.filter((h) => h.score >= lo); }
  function tolName() { return tol <= 15 ? "Exact" : tol >= 85 ? "Loose" : "Balanced"; }

  function enable() {
    if (!box) return;
    const add = box.querySelector("[data-a=add]");
    if (add) { add.disabled = !ticks.size || busy; add.textContent = "Count " + ticks.size; }
    const tr = box.querySelector("[data-a=tray]");
    if (tr) tr.disabled = !sample || busy;
  }

  // ticked: the copies the slider shows that were not tapped off
  function retick() {
    const s = shown();
    for (const h of hits) h.band = h.score >= minScore() - 1e-9 ? "high" : "review";
    ticks = new Set(s.filter((h) => !off.has(h.i)).map((h) => h.i));
    draw();
    outline();
    enable();
  }

  function sumUp() {
    if (!hits.length) return "";
    const pages = new Set(hits.filter((h) => ticks.has(h.i)).map((h) => h.page)).size;
    const offN = shown().length - ticks.size;
    return ticks.size + " found" + (pages > 1 ? " on " + pages + " pages" : "") + (offN ? " (" + offN + " tapped off)" : "") +
      " · " + tolName() + ". Tap a copy on the drawing to leave it out, then Count.";
  }

  function toggle(i) {
    if (off.has(i)) off.delete(i); else off.add(i);
    retick();
    say(sumUp());
  }

  function draw() {
    if (!box) return;
    const body = box.querySelector(".body");
    body.classList.toggle("shut", !listOpen && !!hits.length);
    const lb = box.querySelector("[data-a=list]");
    if (lb) { lb.textContent = listOpen ? "Hide List" : "List"; lb.disabled = !hits.length; }
    if (!hits.length) {
      body.innerHTML = "<p>Type a name for the symbol, then <b>Box a Symbol</b> and drag a box around one copy on the drawing " +
        "(a finger works on an iPad or phone), or tap one in the tray. Every copy is found, turned and mirrored ones too, and outlined to check before it is counted.</p>";
      return;
    }
    const s = shown();
    body.innerHTML = "<div class='grid'>" + s.map((h) =>
      "<div class='hit" + (ticks.has(h.i) ? " on" : "") + (h.score >= 0.9 ? "" : " rv") + "' data-i='" + h.i + "'>" +
      (h.thumb ? "<img alt='' src='data:image/png;base64," + h.thumb + "'>" : "") +
      "<div><input type='checkbox'" + (ticks.has(h.i) ? " checked" : "") + "> p" + (h.page + 1) + " · " + Math.round(h.score * 100) + "%</div></div>").join("") + "</div>";
    for (const c of body.querySelectorAll(".hit")) {
      c.onclick = (e) => { if (e.target.tagName === "INPUT") e.stopPropagation(); toggle(+c.dataset.i); };
    }
  }

  // ---- the outlines on the drawing --------------------------------------
  function clearOutlines() { document.querySelectorAll(".qsSymHits").forEach((d) => d.remove()); }

  function outline() {
    clearOutlines();
    const app = window.PDFViewerApplication;
    if (!box || !hits.length || !app || !app.pdfViewer) return;
    const s = shown();
    const byPage = {};
    for (const h of s) (byPage[h.page] = byPage[h.page] || []).push(h);
    if (area) (byPage[area.page] = byPage[area.page] || []);
    for (const k of Object.keys(byPage)) {
      const pv = app.pdfViewer.getPageView(+k);
      if (!pv || !pv.div || !pv.viewport) continue;
      const vp = pv.viewport, layer = document.createElement("div");
      layer.className = "qsSymHits";
      for (const h of byPage[k]) {
        const r = vp.convertToViewportRectangle(h.box);
        const x = Math.min(r[0], r[2]), y = Math.min(r[1], r[3]), w = Math.abs(r[2] - r[0]), hh = Math.abs(r[3] - r[1]);
        const d = document.createElement("div");
        d.className = "qsSymHit" + (ticks.has(h.i) ? "" : " off");
        d.dataset.i = h.i;
        d.title = (ticks.has(h.i) ? "Counted" : "Left out") + " · " + Math.round(h.score * 100) + "% · tap to " + (ticks.has(h.i) ? "leave it out" : "count it");
        const pad = 3;
        Object.assign(d.style, { left: ((x - pad) / vp.width * 100) + "%", top: ((y - pad) / vp.height * 100) + "%",
          width: ((w + 2 * pad) / vp.width * 100) + "%", height: ((hh + 2 * pad) / vp.height * 100) + "%" });
        d.addEventListener("click", (e) => { e.preventDefault(); e.stopPropagation(); toggle(h.i); });
        layer.appendChild(d);
      }
      if (area && area.page === +k) {
        const pts = (area.poly || [[area.box[0], area.box[1]], [area.box[2], area.box[1]], [area.box[2], area.box[3]], [area.box[0], area.box[3]]])
          .map((p) => vp.convertToViewportPoint(p[0], p[1])).map((p) => (p[0] / vp.width * 100) + "," + (p[1] / vp.height * 100));
        layer.insertAdjacentHTML("afterbegin", "<svg class='qsSymArea' viewBox='0 0 100 100' preserveAspectRatio='none'>" +
          "<polygon points='" + pts.join(" ") + "' fill='rgba(200,16,46,.05)' stroke='#c8102e' stroke-width='0.3' stroke-dasharray='1 0.6' vector-effect='non-scaling-stroke'/></svg>");
      }
      pv.div.appendChild(layer);
    }
  }

  // ---- a polygon tapped on the page (the search area) --------------------
  function dragPoly(ask) {
    const app = window.PDFViewerApplication;
    const pno = app.page - 1;
    const pv = app.pdfViewer.getPageView(pno);
    if (!pv || !pv.div) return Promise.resolve(null);
    return new Promise((res) => {
      const div = pv.div, pts = [];
      const cover = document.createElement("div");
      cover.id = "qsSymPoly";
      cover.style.cssText = "position:absolute;inset:0;z-index:50;cursor:crosshair;touch-action:none;background:rgba(200,16,46,.04)";
      cover.innerHTML = "<svg style='position:absolute;inset:0;width:100%;height:100%;overflow:visible'><polygon fill='rgba(200,16,46,.10)' stroke='#c8102e' stroke-width='2'/></svg>";
      const bar = document.createElement("div");
      bar.style.cssText = "position:fixed;left:50%;top:12px;transform:translateX(-50%);z-index:200001;background:#c8102e;color:#fff;" +
        "padding:10px 14px;border-radius:8px;font:15px system-ui,sans-serif;display:flex;gap:10px;align-items:center;box-shadow:0 4px 16px rgba(0,0,0,.25)";
      bar.innerHTML = "<span></span><button data-d='1' style='min-height:40px;padding:0 14px;border-radius:6px;border:0;font:inherit'>Done</button>" +
        "<button style='min-height:40px;padding:0 14px;border-radius:6px;border:0;font:inherit'>Cancel</button>";
      bar.querySelector("span").textContent = ask || "Tap around where to look, then Done";
      div.appendChild(cover);
      document.body.appendChild(bar);
      const poly = cover.querySelector("polygon");
      const fin = (v) => { cover.remove(); bar.remove(); res(v); };
      const done = () => {
        if (pts.length < 3) return (bar.querySelector("span").textContent = "Tap at least three points, then Done");
        const r = div.getBoundingClientRect(), vp = pv.viewport, k = vp.width / r.width;
        fin({ page: pno, poly: pts.map((p) => vp.convertToPdfPoint(p[0] * k, p[1] * k)) });
      };
      bar.querySelector("[data-d]").onclick = done;
      bar.querySelectorAll("button")[1].onclick = () => fin(null);
      cover.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        const r = div.getBoundingClientRect();
        pts.push([e.clientX - r.left, e.clientY - r.top]);
        poly.setAttribute("points", pts.map((p) => p.join(",")).join(" "));
      });
      cover.addEventListener("dblclick", (e) => { e.preventDefault(); pts.pop(); done(); });
    });
  }

  // ---- the tray (this device) --------------------------------------------
  function trayRead() { try { const t = JSON.parse(localStorage.getItem(TRAY) || "[]"); return Array.isArray(t) ? t : []; } catch (e) { return []; } }
  function trayWrite(t) { try { localStorage.setItem(TRAY, JSON.stringify(t.slice(0, 60))); return true; } catch (e) { return false; } }
  function trayDraw() {
    if (!box) return;
    const t = trayRead(), el = box.querySelector(".tray");
    let h = t.map((e, i) => "<div class='chip' data-n='" + i + "' title='Count " + esc(e.name) + " (tap; long-press to take it out)'>" +
      "<img alt='' src='data:image/png;base64," + esc(e.png) + "'><div>" + esc(e.name) + "</div></div>").join("");
    for (let i = t.length; i < TRAY_MIN; i++) h += "<div class='chip empty' title='Count a symbol, then Save to Tray'>empty</div>";
    el.innerHTML = h;
    for (const c of el.querySelectorAll(".chip[data-n]")) {
      let held = null;
      c.addEventListener("pointerdown", () => { held = setTimeout(() => { held = "x"; dropTray(+c.dataset.n); }, 700); });
      c.addEventListener("pointerup", () => { if (held !== "x") { clearTimeout(held); useTray(+c.dataset.n); } held = null; });
      c.addEventListener("pointerleave", () => { if (held && held !== "x") clearTimeout(held); held = null; });
      c.addEventListener("contextmenu", (e) => { e.preventDefault(); });
    }
  }
  function saveTray() {
    const name = box.querySelector("[data-k=name]").value.trim() || last.name;
    if (!sample) return say("Box a symbol first.", true);
    if (!name) return say("Type a name for the symbol first.", true);
    const t = trayRead().filter((e) => e.name.toLowerCase() !== name.toLowerCase());
    t.unshift({ name, png: sample });
    if (!trayWrite(t)) return say("This device has no room to keep it.", true);
    trayDraw();
    say(name + " is in the tray: tap it to count it on another page or job.");
  }
  function dropTray(n) {
    const t = trayRead(), e = t[n];
    if (!e) return;
    t.splice(n, 1); trayWrite(t); trayDraw();
    say(e.name + " was taken out of the tray.");
  }
  function useTray(n) {
    const e = trayRead()[n];
    if (!e) return;
    box.querySelector("[data-k=name]").value = e.name;
    return find({ sample: e.png, name: e.name });
  }

  // ---- the search ---------------------------------------------------------
  async function find(o) {
    const name = (o.name || box.querySelector("[data-k=name]").value).trim();
    const where = box.querySelector("[data-k=where]").value;
    const all = where === "all";
    const app = window.PDFViewerApplication;
    last = { name, all };
    return run(async () => {
      say("Loading the symbol finder (the first time takes a moment)…");
      await window.QSPy.ready(say);
      await window.QSPy.ensure(["numpy", "opencv-python"], say);
      say(area ? "Looking for copies in the area you drew…" : all ? "Looking for copies on every page…" : "Looking for copies on this page…");
      const bytes = await jobBytes();
      const page = o.page != null ? o.page : area ? area.page : app.page - 1;
      const args = { path: JOB, page, all_pages: all, group: name };
      if (o.sample) args.sample = o.sample; else args.rect = o.rect;
      if (area) args.area = area.poly ? { poly: area.poly } : { box: area.box };
      const r = await window.QSPy.call("count_find", args, { [JOB]: bytes });
      hits = r.hits; sample = r.sample || o.sample || ""; off = new Set();
      lim = { exact: r.exact || 0.97, loose: r.loose || 0.8 };
      const smp = box.querySelector(".smp");
      if (smp && sample) { smp.src = "data:image/png;base64," + sample; smp.hidden = false; }
      retick();
      say(hits.length ? sumUp() : "No copies found" + (name ? " that aren't counted already" : "") +
        ". Box the symbol a little tighter, look on every page, or slide toward Loose.", !hits.length);
      return r;
    });
  }

  async function boxIt() {
    const name = box.querySelector("[data-k=name]").value.trim();
    if (!name) return say("Type a name for the symbol first (for example Door).", true);
    const T = window.QSPdfTools;
    if (!T || !T.dragBox) return say("This build can't box a symbol.", true);
    box.style.display = "none"; clearOutlines();
    const got = await T.dragBox("Drag a box around one " + name);
    box.style.display = "";
    if (!got) { outline(); return say("No symbol boxed."); }
    if (area && area.page !== got.page) area = null;
    return find({ rect: got.rect, page: got.page, name });
  }

  async function whereChanged() {
    const sel = box.querySelector("[data-k=where]"), v = sel.value;
    if (v === "box" || v === "poly") {
      box.style.display = "none"; clearOutlines();
      const T = window.QSPdfTools;
      const got = v === "box" ? (T && T.dragBox ? await T.dragBox("Drag a box around where to look") : null)
        : await dragPoly("Tap around where to look, then Done");
      box.style.display = "";
      if (!got) { sel.value = area ? sel.value : "page"; outline(); return say("No area drawn."); }
      area = v === "box" ? { page: got.page, box: got.rect } : { page: got.page, poly: got.poly };
    } else area = null;
    if (sample) return find({ sample, name: box.querySelector("[data-k=name]").value });
    outline();
    say(area ? "Now Box a Symbol: copies are looked for in the area you drew." : "");
  }

  function addTicked() {
    return run(async () => {
      const bytes = await jobBytes();
      const got = await window.QSPy.call("count_add", { path: JOB, out: NEXT, group: last.name || box.querySelector("[data-k=name]").value, keep: Array.from(ticks) }, { [JOB]: bytes });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      // the new counts are the desktop's own marks: show them in the
      // takeoff (as a job opened from a file), so Save Job keeps them
      if (window.QSJobs && window.QSJobs.opened) await window.QSJobs.opened(window.PDFViewerApplication);
      hits = []; ticks = new Set(); off = new Set();
      clearOutlines();
      draw();
      say("Counted " + got.added + " × " + got.group + ". They are in the takeoff and the estimate; Save Job keeps them.");
      return got;
    });
  }

  function open() {
    if (!window.PDFViewerApplication || !window.PDFViewerApplication.pdfDocument) return W().tell && W().tell("Open a drawing first.");
    css();
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsCount";
    box.innerHTML = "<div class='box'><div class='hd'><img class='smp' alt='' hidden><b>Count Symbol</b>" +
      "<input type='text' data-k='name' placeholder='Name, e.g. Door'>" +
      "<select data-k='where' title='Where to look'><option value='page'>This page</option><option value='all'>Every page</option>" +
      "<option value='box'>A box I draw</option><option value='poly'>A polygon I draw</option></select>" +
      "<button class='main' data-a='box'>Box a Symbol</button><button class='main' data-a='add' disabled>Count 0</button>" +
      "<button class='x'>Close</button></div>" +
      "<div class='top'><label class='sl'>Exact <input type='range' min='0' max='100' step='1' data-k='tol' " +
      "title='Exact shows only copies that match closely; Loose shows less certain ones too. Instant: no new search.'> Loose</label>" +
      // Tick at (Dec 16): the slider set to a certainty, in words
      "<select data-k='sure' title='Tick at: how sure a copy must be to count'><option value=''>Tick at…</option>" +
      "<option value='0.95'>95% and up</option><option value='0.9'>90% and up</option><option value='0.85'>85% and up</option>" +
      "<option value='0.8'>80% and up</option></select>" +
      "<button data-a='list'>List</button><button data-a='tray' disabled>Save to Tray</button></div>" +
      "<div class='tray'></div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector("[data-k=name]").value = last.name;
    box.querySelector("[data-k=where]").value = last.all ? "all" : "page";
    box.querySelector(".x").onclick = close;
    box.querySelector("[data-a=box]").onclick = boxIt;
    box.querySelector("[data-a=add]").onclick = addTicked;
    box.querySelector("[data-a=tray]").onclick = saveTray;
    box.querySelector("[data-a=list]").onclick = () => { listOpen = !listOpen; draw(); };
    box.querySelector("[data-k=where]").onchange = whereChanged;
    const sl = box.querySelector("[data-k=tol]");
    sl.value = String(tol);
    sl.oninput = () => { tol = +sl.value; box.querySelector("[data-k=sure]").value = ""; retick(); if (hits.length) say(sumUp()); };
    box.querySelector("[data-k=sure]").onchange = (e) => {
      const s = Number(e.target.value);
      if (!s) return;
      tol = Math.round(Math.max(0, Math.min(100, (lim.exact - s) / (lim.exact - lim.loose) * 100)));
      sl.value = String(tol);
      retick();
      if (hits.length) say(sumUp());
    };
    trayDraw();
    draw();
    enable();
    place();
    if (!place.t) place.t = setInterval(place, 700);
    const app = window.PDFViewerApplication;
    if (app.eventBus && !open.bus) { open.bus = true; app.eventBus.on("pagerendered", () => { if (box && hits.length) outline(); }); }
    return box;
  }

  // above anything else fixed to the bottom of the screen (the first-run
  // error reports notice), never under it
  function place() {
    if (!box) return;
    let low = 0;
    for (const id of ["qsTelemetryBar", "qsPhoneBar", "qsTabletBar"]) {
      const el = document.getElementById(id);
      if (!el || el.hidden || getComputedStyle(el).display === "none" || getComputedStyle(el).position !== "fixed") continue;
      const r = el.getBoundingClientRect();
      if (r.height && r.top > innerHeight / 3) low = Math.max(low, innerHeight - r.top);
    }
    box.style.bottom = (low ? low + 8 : (innerWidth <= 700 ? 0 : 14)) + "px";
    const inner = box.querySelector(".box");
    if (inner) { inner.style.maxHeight = Math.max(150, innerHeight - (low ? low + 8 : 0) - 70) + "px"; inner.style.overflowY = "auto"; }
  }

  function close() { if (box) { box.remove(); box = null; } if (place.t) { clearInterval(place.t); place.t = null; } clearOutlines(); hits = []; ticks = new Set(); off = new Set(); area = null; }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    // the top row on a wide computer screen; iPhones and Android phones
    // get it in More tools (web-phone.js)
    const tip = "Count Symbol: box one symbol and every copy is counted, turned and mirrored ones too";
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebRfi") || (i > 30 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebCount")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebCount"; b.textContent = "Count Symbol"; b.title = tip;
      b.dataset.qsShort = "Count";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (the iPad; on a computer too)
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsCountMenuBtn")) {
      const m = document.createElement("button");
      m.id = "qsCountMenuBtn"; m.type = "button"; m.className = "toolbarButton labeled";
      m.innerHTML = "<span>Count Symbol</span>";
      m.title = tip;
      m.addEventListener("click", () => {
        const a = window.PDFViewerApplication;
        if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
        open();
      });
      const before = document.getElementById("qs3DMenuBtn") || document.getElementById("qsRfiListBtn");
      if (before && sec.contains(before)) before.before(m); else sec.insertBefore(m, sec.firstChild);
    }
  }

  window.QSCount = { open, close, boxIt, addTicked, saveTray, useTray, state: () => ({ hits, ticks, off, last, tol, area, tray: trayRead() }) };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 160), 0)).catch((e) => console.error("count symbol:", e));
  });
})();
