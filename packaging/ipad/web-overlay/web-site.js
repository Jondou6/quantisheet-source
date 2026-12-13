// QuantiSheet on the web - Aerial Site Takeoff (Dec 12: what the
// paid aerial takeoff services do, free): the desktop's Aerial Photo Page,
// site items, Find Turf & Pavement and trade quantities (app/aerial.py,
// app/sitetakeoff.py, app/aerial_find.py through app/webapi_site.py and
// web-py.js) on a computer, an iPad, an iPhone or an Android phone.
//
//   Photo       an address (OpenStreetMap's Nominatim finds it) or a
//               latitude, longitude; the free USGS photo of the site at a
//               known size, added to the job as a page in real feet (or
//               opened as a new PDF when none is open)
//   Measure     a button per site item starts the takeoff tool on it
//   Find        lawn, asphalt and concrete outlined from the photo and its
//               infrared; tick the right ones and they become measurements
//   Quantities  paving, sealcoat, striping, landscape maintenance and snow
//               quantities; Add to Estimate (linked lines), Excel
//
// This device fetches the photo from the USGS (imagery.nationalmap.gov)
// and the address from nominatim.openstreetmap.org. The job PDF is never
// uploaded: only the address typed, or the site's place, leaves it.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf", PHOTO = "/job/site-photo.jpg",
    FC = "/job/site-fc.png", XLSX = "/job/site.xlsx";
  const NAIP = "https://imagery.nationalmap.gov/arcgis/rest/services/USGSNAIPPlus/ImageServer/exportImage";
  const GEO = "https://nominatim.openstreetmap.org/search";
  const KEEP = "qs-site-takeoff";
  const TIP = "Aerial Site Takeoff: a free USGS photo of the site by address, then paving, sealcoat, " +
    "striping, lawn care and snow quantities from what you measure on it";
  const SIZES = [[500, "500 ft (a pad or small lot)"], [1000, "1,000 ft (a site)"], [2000, "2,000 ft (a big site)"]];
  let box = null, busy = false, photo = null, info = null, found = null, abort = null;

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function app() { return window.PDFViewerApplication; }
  function W() { return window.QSWeb || {}; }
  function fmt(v, d) { return Number(v).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d }); }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsSite{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsSite .box{background:#f6f7f8;border-radius:14px;width:min(1000px,97vw);height:min(820px,94vh);display:flex;flex-direction:column;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;overflow:hidden;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsSite .hd{display:flex;align-items:center;gap:10px;padding:14px 18px 8px;background:#fff}" +
      "#qsSite .hd b{font-size:19px;margin-right:auto}" +
      "#qsSite .tabs{display:flex;gap:4px;padding:0 14px;background:#fff;border-bottom:1px solid #e5e7eb;overflow-x:auto}" +
      "#qsSite .tabs button{border:none;border-bottom:3px solid transparent;border-radius:0;background:none;height:40px;flex:none}" +
      "#qsSite .tabs button.on{border-bottom-color:#0e6a60;color:#0e6a60}" +
      "#qsSite button{height:34px;padding:0 13px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;" +
      "font:600 13px system-ui,-apple-system,'Segoe UI',sans-serif;cursor:pointer}" +
      "#qsSite button:hover{background:#f1f3f5}" +
      "#qsSite button.main{background:#0e6a60;border-color:#0e6a60;color:#fff}#qsSite button.main:hover{background:#0b5a51}" +
      "#qsSite button:disabled{opacity:.45;cursor:default}" +
      "#qsSite .msg{padding:8px 18px;color:#5f6470;font-size:13px;min-height:18px}#qsSite .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsSite .body{flex:1;overflow:auto;padding:0 18px 18px;-webkit-overflow-scrolling:touch}" +
      "#qsSite .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}" +
      "#qsSite input,#qsSite select{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 10px;font:14px system-ui,sans-serif;background:#fff}" +
      "#qsSite input.addr{flex:1;min-width:220px}" +
      "#qsSite .pic{position:relative;background:#e5e7eb;border-radius:10px;overflow:hidden;max-width:100%}" +
      "#qsSite .pic img,#qsSite .pic canvas{display:block;max-width:100%;height:auto}" +
      "#qsSite .grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:8px;margin:6px 0 14px}" +
      "#qsSite .grid button{height:auto;min-height:44px;text-align:left;padding:6px 10px;display:flex;gap:8px;align-items:center}" +
      "#qsSite .sw{display:inline-block;width:14px;height:14px;border-radius:3px;border:1px solid rgba(0,0,0,.25);flex:none}" +
      "#qsSite h4{margin:14px 0 4px;font-size:14px}" +
      "#qsSite .note{color:#5f6470;font-size:12.5px}" +
      "#qsSite table{border-collapse:collapse;width:100%;background:#fff;border:1px solid #e5e7eb;border-radius:8px;font-size:13px}" +
      "#qsSite th,#qsSite td{padding:6px 8px;border-bottom:1px solid #eef0f2;text-align:left}#qsSite td.n{text-align:right;white-space:nowrap}" +
      "#qsSite .params{display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:6px 12px}" +
      "#qsSite .params label{display:flex;flex-direction:column;font-size:12px;color:#5f6470}" +
      "#qsSite .params input{width:100%;box-sizing:border-box}" +
      "#qsSite .chk{display:flex;gap:6px;align-items:center;background:#fff;border:1px solid #d1d5db;border-radius:999px;padding:4px 10px;cursor:pointer}" +
      "#qsSite .found label{display:flex;gap:8px;align-items:center;padding:6px 4px;border-bottom:1px solid #eef0f2;cursor:pointer}" +
      "@media (max-width: 700px){#qsSite .box{width:100vw;height:100vh;border-radius:0}#qsSite .body{padding:0 12px 14px}" +
      "#qsSite .hd{padding:12px 12px 6px}#qsSite .msg{padding:8px 12px}}" +
      "@media (pointer: coarse){#qsSite button{min-height:44px;min-width:44px;font-size:15px}#qsSite input,#qsSite select{height:44px;font-size:16px}}" +
      "html body.qsTablet #qsWebSite{display:none!important}" +
      "#qsSiteMenu span{padding-inline-start:4px}" +
      "@media (max-width: 1299px){html body:not(.qsPhone) #qsWebSite{display:none!important}}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  function kept() {
    try { return JSON.parse(localStorage.getItem(KEEP) || "{}") || {}; } catch (e) { return {}; }
  }
  function keep(k, v) {
    try { const o = kept(); o[k] = v; localStorage.setItem(KEEP, JSON.stringify(o)); } catch (e) { /* private */ }
  }

  // ---- the math the desktop's aerial.py does ---------------------------
  const R = 6378137;
  function bbox(lat, lon, wft, hft) {
    const k = 1 / Math.cos(lat * Math.PI / 180);
    const hw = wft * 0.3048 / 2 * k, hh = hft * 0.3048 / 2 * k;
    const x = R * lon * Math.PI / 180, y = R * Math.log(Math.tan(Math.PI / 4 + lat * Math.PI / 360));
    return [x - hw, y - hh, x + hw, y + hh];
  }
  function naipUrl(lat, lon, wft, hft, wpx, hpx, infrared) {
    const q = new URLSearchParams({ bbox: bbox(lat, lon, wft, hft).map((v) => v.toFixed(2)).join(","), bboxSR: "3857",
      imageSR: "3857", size: wpx + "," + hpx, format: infrared ? "png" : "jpgpng",
      interpolation: "RSP_BilinearInterpolation", f: "image" });
    if (infrared) q.set("bandIds", "3,0,1");
    return NAIP + "?" + q.toString();
  }
  function shifted(lat, lon, eft, nft) {
    return [lat + nft / 364609.0, lon + eft / (364609.0 * Math.cos(lat * Math.PI / 180))];
  }

  async function getBytes(url, what, seconds) {
    abort = new AbortController();
    const t = setTimeout(() => abort.abort(), seconds * 1000);
    try {
      const r = await fetch(url, { signal: abort.signal });
      if (!r.ok) throw new Error(what + " answered " + r.status + ".");
      const type = r.headers.get("content-type") || "";
      const b = new Uint8Array(await r.arrayBuffer());
      if (!/image/.test(type)) throw new Error(what + " didn't send a photo.");
      return b;
    } catch (e) {
      if (e && e.name === "AbortError") throw new Error(what + " didn't answer in time (it can be slow). Try again in a minute.");
      if (e instanceof TypeError) throw new Error("Couldn't reach " + what + ". Check the internet connection.");
      throw e;
    } finally { clearTimeout(t); abort = null; }
  }

  async function geocode(q) {
    const m = /^\s*(-?\d{1,2}\.\d+)\s*,\s*(-?\d{1,3}\.\d+)\s*$/.exec(q || "");
    if (m) return { lat: parseFloat(m[1]), lon: parseFloat(m[2]), matched: q.trim() };
    if (!String(q || "").trim()) throw new Error("Type the site's address, or its latitude, longitude.");
    let r;
    try {
      r = await fetch(GEO + "?" + new URLSearchParams({ format: "jsonv2", limit: "1", countrycodes: "us", q }).toString(),
        { headers: { Accept: "application/json" } });
    } catch (e) { throw new Error("Couldn't reach the address service. Check the internet connection, or type latitude, longitude."); }
    if (!r.ok) throw new Error("The address service answered " + r.status + ". Try latitude, longitude.");
    const hits = await r.json();
    if (!Array.isArray(hits) || !hits.length) throw new Error("No match for \"" + q + "\". Aerial photos cover the United States only: check the address, or type latitude, longitude.");
    return { lat: parseFloat(hits[0].lat), lon: parseFloat(hits[0].lon), matched: hits[0].display_name || q };
  }

  // ---- Python ----------------------------------------------------------
  async function jobBytes() {
    const a = app();
    return window.QSJobs ? (await window.QSJobs.jobBytes(a)).bytes : await a.pdfDocument.saveDocument();
  }
  async function call(name, args, files) {
    await window.QSPy.ready(say);
    await new Promise((r) => setTimeout(r, 30));
    return window.QSPy.call(name, args, files);
  }
  async function withJob(name, args, extra) {
    const files = Object.assign({ [JOB]: await jobBytes() }, extra || {});
    return call(name, Object.assign({ path: JOB }, args), files);
  }

  async function run(fn) {
    if (busy) return null;
    busy = true;
    box && box.querySelectorAll(".body button").forEach((b) => { b.dataset.was = b.disabled ? "1" : ""; b.disabled = true; });
    try { return await fn(); } catch (e) {
      console.error("site takeoff:", e, e && e.trace);
      say("That didn't work: " + (e && e.message), true);
      return null;
    } finally {
      busy = false;
      box && box.querySelectorAll(".body button").forEach((b) => { b.disabled = b.dataset.was === "1"; });
    }
  }

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  function pageNo() { return Math.max(0, (app().page || 1) - 1); }

  // ---- Photo -----------------------------------------------------------
  function drawPhoto() {
    const b = box.querySelector(".body");
    const k = kept();
    const size = k.size || 1000;
    b.innerHTML = "<p class='note'>Find the site by address, or type its latitude, longitude (\"33.78, -79.09\"). The free " +
      "USGS photo (imagery.nationalmap.gov) comes at a known size, so the page is in real feet. Only the address or the " +
      "site's place is sent; your PDF stays here.</p>" +
      "<div class='row'><input class='addr' type='text' autocomplete='street-address' placeholder='Address, or latitude, longitude' value='" +
      esc(k.addr || "") + "'><select class='size'>" + SIZES.map((s) => "<option value='" + s[0] + "'" + (s[0] === size ? " selected" : "") +
      ">" + esc(s[1]) + "</option>").join("") + "</select><button class='main' data-a='get'>Get Photo</button></div>" +
      "<div class='row nav' hidden><button data-a='w'>West</button><button data-a='n'>North</button><button data-a='s'>South</button>" +
      "<button data-a='e'>East</button><button data-a='wider'>Wider</button><button data-a='closer'>Closer</button>" +
      "<button class='main' data-a='add'>" + (app().pdfDocument ? "Add Page to This Job" : "Open as a New PDF") + "</button></div>" +
      "<div class='pic' hidden><img alt='Aerial photo of the site'></div>" +
      "<p class='note credit'></p>";
    const addr = b.querySelector(".addr");
    addr.onkeydown = (e) => { if (e.key === "Enter") b.querySelector("[data-a=get]").click(); };
    b.querySelector("[data-a=get]").onclick = () => run(async () => {
      keep("addr", addr.value); keep("size", Number(b.querySelector(".size").value));
      say("Finding the address…");
      const g = await geocode(addr.value);
      await fetchPhoto(g.lat, g.lon, Number(b.querySelector(".size").value), g.matched);
    });
    const move = (dx, dy) => run(() => photo && fetchPhoto(...shifted(photo.lat, photo.lon, dx * photo.wft / 3, dy * photo.wft / 3), photo.wft, photo.matched));
    b.querySelector("[data-a=w]").onclick = () => move(-1, 0);
    b.querySelector("[data-a=e]").onclick = () => move(1, 0);
    b.querySelector("[data-a=n]").onclick = () => move(0, 1);
    b.querySelector("[data-a=s]").onclick = () => move(0, -1);
    b.querySelector("[data-a=wider]").onclick = () => run(() => photo && fetchPhoto(photo.lat, photo.lon, Math.min(4000, photo.wft * 2), photo.matched));
    b.querySelector("[data-a=closer]").onclick = () => run(() => photo && fetchPhoto(photo.lat, photo.lon, Math.max(250, photo.wft / 2), photo.matched));
    b.querySelector("[data-a=add]").onclick = () => run(addPage);
    if (photo) showPhoto();
  }

  async function fetchPhoto(lat, lon, wft, matched) {
    const hft = wft * 0.75;
    const fpp = Math.max(1, wft / 4000);
    const wpx = Math.round(wft / fpp), hpx = Math.round(hft / fpp);
    say("Getting the USGS photo… it can take 20 to 80 seconds.");
    const bytes = await getBytes(naipUrl(lat, lon, wft, hft, wpx, hpx, false), "The USGS imagery service", 150);
    photo = { lat, lon, wft, hft, bytes, matched };
    showPhoto();
    say("Center the site with the arrows (each moves a third of the photo), then add the page.");
  }

  function showPhoto() {
    const b = box.querySelector(".body");
    const pic = b.querySelector(".pic"), img = pic.querySelector("img");
    if (img.src && img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
    img.src = URL.createObjectURL(new Blob([photo.bytes], { type: "image/jpeg" }));
    pic.hidden = false;
    b.querySelector(".nav").hidden = false;
    b.querySelector(".credit").textContent = (photo.matched ? photo.matched + ". " : "") + fmt(photo.wft, 0) + " by " +
      fmt(photo.hft, 0) + " ft. Imagery: USGS NAIP Plus (public domain). Address search: Nominatim, © OpenStreetMap contributors.";
  }

  async function addPage() {
    if (!photo) return;
    say("Making the photo page…");
    const args = { photo: PHOTO, lat: photo.lat, lon: photo.lon, width_ft: photo.wft, height_ft: photo.hft,
      matched: photo.matched || "", out: NEXT };
    const open = !!app().pdfDocument;
    const got = open ? await withJob("site_photo_page", args, { [PHOTO]: photo.bytes })
      : await call("site_photo_page", args, { [PHOTO]: photo.bytes });
    const next = await window.QSPy.readFile(NEXT);
    if (open && window.QSEdit && window.QSEdit.reloadBytes) {
      await window.QSEdit.reloadBytes(next);
    } else {
      if (W().setName) W().setName("Aerial - " + String(photo.matched || "site").split(",")[0].replace(/[\\/:*?"<>|]/g, "") + ".pdf");
      await app().open({ data: next });
      await new Promise((res) => {
        const done = () => { app().eventBus.off("pagesloaded", done); res(); };
        app().eventBus.on("pagesloaded", done);
        setTimeout(res, 8000);
      });
    }
    if (window.QSTakeoff && window.QSTakeoff.setScale) {
      window.QSTakeoff.setScale(got.page, { ppu: got.ppu, unit: got.unit, name: got.name });
    }
    app().page = got.page + 1;
    info = null; found = null;
    say("Photo page " + (got.page + 1) + " added, its scale set (" + got.name + "). Check it against a parking stall (about 9 ft wide), then Measure.");
    tab("measure");
  }

  // ---- Measure ---------------------------------------------------------
  let items = null;
  async function itemList() {
    if (items) return items;
    const got = await call("site_quantities", {});           // no job: the lists only
    items = got;
    return got;
  }

  function swatch(c) { return "<span class='sw' style='background:rgb(" + c.map((v) => Math.round(v * 255)).join(",") + ")'></span>"; }

  async function drawMeasure() {
    const b = box.querySelector(".body");
    b.innerHTML = "<p class='note'>Go to the photo page, tap an item, then measure it: areas by tapping around, lengths along, " +
      "counts one tap each. The takeoff column shows the totals. Stripes, curbs and stalls are too thin to find on the photo: " +
      "trace and count them here.</p><div class='lists'></div>";
    const got = await itemList();
    const words = { area: "Areas", length: "Lengths", count: "Counts" };
    let h = "";
    for (const m of ["area", "length", "count"]) {
      h += "<h4>" + words[m] + "</h4><div class='grid'>" + got.items.filter((it) => it.measure === m).map((it) =>
        "<button data-k='" + esc(it.key) + "' title='" + esc(it.tip) + "'>" + swatch(it.color) + "<span>" + esc(it.name) + "</span></button>").join("") + "</div>";
    }
    b.querySelector(".lists").innerHTML = h;
    b.querySelectorAll("[data-k]").forEach((btn) => {
      btn.onclick = () => {
        const it = got.items.find((x) => x.key === btn.dataset.k);
        if (!app().pdfDocument) return say("Add a photo page first (the Photo tab), or open a site plan.", true);
        close();
        if (window.QSTakeoff && window.QSTakeoff.takeWith) window.QSTakeoff.takeWith(it.name, it.measure);
        const how = { area: "tap around it, then Done", length: "tap along it, then Done", count: "tap each one" }[it.measure];
        if (W().tell) W().tell("Site takeoff: " + it.name + " - " + how + ".");
      };
    });
  }

  // ---- Find ------------------------------------------------------------
  function drawFind() {
    const b = box.querySelector(".body");
    b.innerHTML = "<p class='note'>Outlines lawn, asphalt and concrete on this photo page from its colours and, where the USGS " +
      "photo has it, its infrared. Flat roofs can look like paving and shade hides what is under it: untick what isn't right. " +
      "The ticked ones become measurements.</p>" +
      "<div class='row'><label class='chk'><input type='checkbox' class='ir' checked> Use the photo's infrared (from USGS)</label>" +
      "<button class='main' data-a='find'>Find Turf &amp; Pavement</button>" +
      "<button data-a='add' hidden>Add Ticked to Takeoff</button></div>" +
      "<div class='pic' hidden><canvas></canvas></div><div class='found'></div>";
    b.querySelector("[data-a=find]").onclick = () => run(find);
    b.querySelector("[data-a=add]").onclick = () => addFound();
    if (found) showFound();
  }

  async function find() {
    if (!app().pdfDocument) return say("Add a photo page first (the Photo tab).", true);
    const b = box.querySelector(".body");
    say("Loading the photo reader (first time only)…");
    await window.QSPy.ready(say);
    await window.QSPy.ensure(["numpy", "opencv-python"], say);
    const page = pageNo();
    const bytes = await jobBytes();
    info = await call("site_page", { path: JOB, page }, { [JOB]: bytes });
    if (!info.aerial) return say("This page isn't an aerial photo page. Go to one, or add one from the Photo tab.", true);
    let extra = {}, why = "";
    if (b.querySelector(".ir").checked && info.lat != null && info.w_px) {
      say("Getting the infrared from USGS… it can take a minute.");
      try {
        extra = { [FC]: await getBytes(naipUrl(info.lat, info.lon, info.width_ft, info.height_ft, info.w_px, info.h_px, true),
          "The USGS imagery service", 150) };
      } catch (e) { why = e.message; }
    }
    say("Looking at the photo…");
    const got = await call("site_find", { path: JOB, page, fc: extra[FC] ? FC : null }, Object.assign({ [JOB]: bytes }, extra));
    found = { page, list: got.found.map((f) => Object.assign({ on: true }, f)), summary: got.summary, w: got.page_w, h: got.page_h };
    await showFound();
    say(got.summary + (why ? " (Infrared not used: " + why + ")" : ""));
  }

  async function showFound() {
    const b = box.querySelector(".body");
    const list = b.querySelector(".found");
    const add = b.querySelector("[data-a=add]");
    add.hidden = !found.list.length;
    list.innerHTML = found.list.map((f, i) => "<label><input type='checkbox' data-i='" + i + "'" + (f.on ? " checked" : "") + ">" +
      swatch(f.color) + "<span>" + esc(f.group) + "</span><span class='note' style='margin-left:auto'>" + fmt(f.area, 0) +
      " sq ft</span></label>").join("");
    list.querySelectorAll("input").forEach((c) => { c.onchange = () => { found.list[+c.dataset.i].on = c.checked; paint(); }; });
    const pic = b.querySelector(".pic");
    pic.hidden = false;
    // the page itself, with the outlines over it
    const pg = await app().pdfDocument.getPage(found.page + 1);
    const vp = pg.getViewport({ scale: Math.min(2, 900 / pg.view[2]) });
    const cv = pic.querySelector("canvas");
    cv.width = Math.round(vp.width); cv.height = Math.round(vp.height);
    found.base = document.createElement("canvas");
    found.base.width = cv.width; found.base.height = cv.height;
    await pg.render({ canvasContext: found.base.getContext("2d"), viewport: vp }).promise;
    found.vp = vp;
    paint();
  }

  function paint() {
    const cv = box && box.querySelector(".pic canvas");
    if (!cv || !found || !found.base) return;
    const g = cv.getContext("2d");
    g.drawImage(found.base, 0, 0);
    for (const f of found.list) {
      if (!f.on) continue;
      g.beginPath();
      f.pts.forEach((p, i) => { const [x, y] = found.vp.convertToViewportPoint(p[0], p[1]); if (i) g.lineTo(x, y); else g.moveTo(x, y); });
      g.closePath();
      const c = "rgba(" + f.color.map((v) => Math.round(v * 255)).join(",");
      g.fillStyle = c + ",0.35)"; g.strokeStyle = c + ",1)"; g.lineWidth = 2;
      g.fill("evenodd"); g.stroke();
    }
  }

  function addFound() {
    const ticks = found.list.filter((f) => f.on);
    if (!ticks.length) return say("Tick the outlines to add.", true);
    const n = window.QSTakeoff && window.QSTakeoff.addMarks ? window.QSTakeoff.addMarks(ticks.map((f) => ({
      page: found.page, type: "area", group: f.group, pts: f.pts, color: f.color }))) : 0;
    found.list = found.list.filter((f) => !f.on);
    showFound();
    say(n + " outline(s) added to the takeoff. Tap one in the takeoff column to delete it if it's wrong. Quantities has the trade numbers.");
  }

  // ---- Quantities ------------------------------------------------------
  function params() { return kept().params || {}; }
  function scopes(all) { const s = kept().scopes; return Array.isArray(s) && s.length ? s : all.map((x) => x[0]); }

  async function drawQty() {
    const b = box.querySelector(".body");
    if (!app().pdfDocument) {
      b.innerHTML = "<p class='note'>Open the job (or add a photo page) and measure the site first.</p>";
      return;
    }
    b.innerHTML = "<div class='row scopes'></div><div class='tbl'><p class='note'>Working it out…</p></div>" +
      "<div class='row'><button class='main' data-a='add'>Add to Estimate</button><button data-a='xl'>Excel</button></div>" +
      "<h4>The numbers used (starting points: use your own)</h4><div class='params'></div>";
    b.querySelector("[data-a=add]").onclick = () => run(async () => {
      const got = await withJob("site_add", { out: NEXT, scopes: scopes(items ? items.scopes : []), params: params() });
      const next = await window.QSPy.readFile(NEXT);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
      say("Added " + got.added.length + " line(s) to the estimate" + (got.updated.length ? ", updated " + got.updated.length : "") +
        ". They follow the takeoff; price them in Estimate.");
    });
    b.querySelector("[data-a=xl]").onclick = () => run(async () => {
      await withJob("site_export", { out: XLSX, scopes: scopes(items ? items.scopes : []), params: params() });
      const name = ((W().name && W().name()) || "site.pdf").replace(/\.pdf$/i, "") + " - Site Takeoff.xlsx";
      download(await window.QSPy.readFile(XLSX), name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet");
      say("Saved " + name + ".");
    });
    await run(refreshQty);
  }

  async function refreshQty() {
    const b = box.querySelector(".body");
    const first = await call("site_quantities", {});
    items = items || first;
    const all = first.scopes;
    const got = await withJob("site_quantities", { scopes: scopes(all), params: params() });
    const on = scopes(all);
    b.querySelector(".scopes").innerHTML = all.map((s) => "<label class='chk'><input type='checkbox' value='" + esc(s[0]) + "'" +
      (on.includes(s[0]) ? " checked" : "") + "> " + esc(s[1]) + "</label>").join("");
    b.querySelectorAll(".scopes input").forEach((c) => {
      c.onchange = () => { keep("scopes", [...b.querySelectorAll(".scopes input:checked")].map((x) => x.value)); run(refreshQty); };
    });
    let h = "";
    if (got.measured.length) {
      h += "<h4>Measured</h4><table><tr><th>Item</th><th>Quantity</th><th>Unit</th><th>Acres</th></tr>" + got.measured.map((m) =>
        "<tr><td>" + esc(m[0]) + "</td><td class='n'>" + fmt(m[1], 2) + "</td><td>" + esc(m[2]) + "</td><td class='n'>" +
        (m[3] === "" ? "" : fmt(m[3], 3)) + "</td></tr>").join("") + "</table>";
      h += "<h4>Trade quantities</h4><table><tr><th>Trade</th><th>Item</th><th>Quantity</th><th>Unit</th><th>From</th></tr>" +
        got.rows.map((r) => "<tr><td>" + esc(r.scope_name) + "</td><td>" + esc(r.desc) + "</td><td class='n'>" + fmt(r.qty, 2) +
          "</td><td>" + esc(r.unit) + "</td><td>" + esc(r.group) + "</td></tr>").join("") + "</table>";
    } else {
      h += "<p class='note'>Nothing measured as a site item yet: use Measure, or Find Turf &amp; Pavement.</p>";
    }
    if (got.problems.length) h += "<p class='msg warn'>" + esc(got.problems.join(" ")) + "</p>";
    b.querySelector(".tbl").innerHTML = h;
    b.querySelector("[data-a=add]").disabled = !got.rows.length;
    b.querySelector("[data-a=xl]").disabled = !got.rows.length;
    const pi = got.param_info, pv = got.params;
    b.querySelector(".params").innerHTML = Object.keys(pi).map((k) => "<label>" + esc(pi[k][1]) + " (" + esc(pi[k][2]) + ")" +
      "<input type='number' inputmode='decimal' step='any' min='" + pi[k][3] + "' max='" + pi[k][4] + "' data-k='" + esc(k) +
      "' value='" + pv[k] + "'></label>").join("");
    b.querySelectorAll(".params input").forEach((inp) => {
      inp.onchange = () => {
        const p = params(); p[inp.dataset.k] = inp.value === "" ? null : Number(inp.value);
        keep("params", p); run(refreshQty);
      };
    });
    say(got.rows.length ? "Quantities follow the takeoff. Add to Estimate puts them on the job as lines to price." : "");
  }

  // ---- the window ------------------------------------------------------
  const TABS = [["photo", "Photo", drawPhoto], ["measure", "Measure", drawMeasure], ["find", "Find Turf & Pavement", drawFind],
    ["quantities", "Quantities", drawQty]];

  function tab(name) {
    if (!box) return;
    box.querySelectorAll(".tabs button").forEach((b) => b.classList.toggle("on", b.dataset.t === name));
    say("");
    const t = TABS.find((x) => x[0] === name);
    Promise.resolve(t[2]()).catch((e) => { console.error("site takeoff:", e); say("That didn't work: " + (e && e.message), true); });
  }

  function open(which) {
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsSite";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Aerial Site Takeoff'><div class='hd'><b>Aerial Site Takeoff</b>" +
      "<button class='x'>Close</button></div><div class='tabs'>" + TABS.map((t) => "<button data-t='" + t[0] + "'>" + esc(t[1]) +
      "</button>").join("") + "</div><div class='msg'></div><div class='body'></div></div>";
    document.body.appendChild(box);
    box.querySelector(".x").onclick = close;
    box.querySelectorAll(".tabs button").forEach((b) => { b.onclick = () => { if (!busy) tab(b.dataset.t); }; });
    let first = which;
    if (!first) {
      const a = app();
      first = !a.pdfDocument ? "photo" : "measure";
    }
    tab(first);
    return box;
  }

  function close() {
    if (abort) abort.abort();
    if (box) {
      // the photo's blob goes with the window (Dec 12 audit)
      const img = box.querySelector(".pic img");
      if (img && img.src && img.src.startsWith("blob:")) URL.revokeObjectURL(img.src);
      box.remove(); box = null;
    }
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;
    } catch (e) { return; }
    css();
    // a computer's wide top row: after RFI Pin (web-rfipin.js)
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebRfi") || (i > 30 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebEstimate")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebSite")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebSite"; b.textContent = "Site Takeoff"; b.title = TIP;
      b.dataset.qsShort = "Site Takeoff";
      b.addEventListener("click", () => open());
      anchor.after(b);
    }
    // the >> menu (the iPad; a computer too)
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsSiteMenu")) {
      const m = document.createElement("button");
      m.id = "qsSiteMenu"; m.type = "button"; m.className = "toolbarButton labeled";
      m.title = TIP;
      m.innerHTML = "<span>Aerial Site Takeoff</span>";
      m.addEventListener("click", () => {
        const a = app();
        if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
        open();
      });
      // with the job tools, just above Team Chat and the page commands
      const before = document.getElementById("qsChatMenu") || document.getElementById("firstPage");
      if (before && sec.contains(before)) before.before(m); else sec.appendChild(m);
    }
  }

  window.QSSite = { open, close, tab, state: () => ({ photo: !!photo, found: found && found.list.length, info }) };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 100), 0)).catch((e) => console.error("site takeoff:", e));
  });
})();
