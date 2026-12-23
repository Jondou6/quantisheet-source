// QuantiSheet on the web - Field (Dec 12): punch items
// with photos and voice notes pinned on the plan from a phone, the job's
// punch list, a packet for each sub, and Site Walk 360 photos tied to
// spots on the plan - the desktop's own app/qa.py, app/fieldpins.py,
// app/punchpacket.py and app/sitewalk.py (through app/webapi_field.py
// and web-py.js), on a computer, an iPad, an iPhone or an Android phone.
//
//   Field (iPhone and Android: More tools; iPad: the >> menu) > Punch Pin
//   (or right-click the drawing, or hold a finger on it) > tap the spot >
//   what needs fixing, who fixes it, photos from the camera, a voice note
//   > Add: a pin goes on that spot and the item goes in the job's punch
//   list inside the PDF, photos and voice notes with it. Punch List shows
//   them (tap a photo, play a note, Ready / Close / Reopen, Go to), Sub
//   Packet makes the file a sub opens in any browser, Import Reply reads
//   their answer back. 360 Photo Here pins a 360 photo (or a plain one)
//   on the spot; Site Walk looks around in each spot's photos and puts
//   two walks side by side. Daily Log (Dec 22) keeps each day's weather,
//   crews, work done, delays, deliveries, visitors, equipment, safety and
//   inspections with photos and voice notes in the PDF too (Draft from
//   Notes sorts typed field notes into those parts; PDF / Excel report).
//   Merge Another Copy brings in another copy's punch items and daily logs.
//   Save PDF keeps all of it. Nothing is uploaded.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  const PHOTO_SIDE = 2400, PANO_KEEP = 15 * 1024 * 1024, PANO_SIDE = 5376;
  let placing = null, banner = null, box = null, busy = false;
  const TIP = "Field: punch items with photos and voice notes pinned on the plan, " +
    "packets for subs, daily logs, and 360 photos of the site";

  function esc(t) { return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c])); }
  function app() { return window.PDFViewerApplication; }
  const urls = [];
  function blobUrl(bytes, type) { const u = URL.createObjectURL(new Blob([bytes], { type })); urls.push(u); return u; }
  function freeUrls() { while (urls.length) URL.revokeObjectURL(urls.pop()); }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsFieldBanner{position:fixed;left:50%;top:76px;transform:translateX(-50%);z-index:199000;background:#1d4ed8;color:#fff;" +
      "border-radius:999px;padding:8px 8px 8px 16px;display:flex;gap:10px;align-items:center;box-shadow:0 6px 20px rgba(0,0,0,.25);" +
      "font:600 14px system-ui,-apple-system,'Segoe UI',sans-serif;max-width:94vw}" +
      "#qsFieldBanner.punch{background:#b3261e}" +
      "#qsFieldBanner button{border:none;border-radius:999px;background:#fff;color:#16181d;font:600 13px system-ui,sans-serif;height:30px;padding:0 12px;cursor:pointer}" +
      "body.qsFieldPlacing #viewerContainer .page{cursor:crosshair}" +
      "#qsField{position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center}" +
      "#qsField .box{background:#fff;border-radius:14px;width:min(640px,96vw);max-height:94vh;display:flex;flex-direction:column;overflow:hidden;" +
      "font:14px/1.4 system-ui,-apple-system,'Segoe UI',sans-serif;color:#16181d;box-shadow:0 18px 50px rgba(0,0,0,.28)}" +
      "#qsField .box.wide{width:min(1100px,98vw);height:min(760px,96vh)}" +
      "#qsField .hd{padding:14px 18px 6px}#qsField .hd b{font-size:18px}#qsField .hd .sub{color:#5f6470;font-size:13px}" +
      "#qsField .bd{padding:6px 18px;overflow:auto;-webkit-overflow-scrolling:touch;flex:1}" +
      "#qsField label{display:block;font-weight:600;font-size:13px;margin:10px 0 4px}" +
      "#qsField input:not([type=file]):not([type=checkbox]),#qsField textarea,#qsField select{width:100%;box-sizing:border-box;border:1px solid #d1d5db;border-radius:8px;padding:8px 10px;font:15px system-ui,sans-serif;background:#fff;color:#16181d}" +
      "#qsField textarea{min-height:70px;resize:vertical}" +
      "#qsField .two{display:flex;gap:10px}#qsField .two>div{flex:1;min-width:0}" +
      "#qsField .ft{display:flex;gap:8px;justify-content:flex-end;padding:12px 18px 16px;border-top:1px solid #eef0f2;align-items:center;flex-wrap:wrap}" +
      "#qsField .msg{margin-right:auto;color:#5f6470;font-size:13px}#qsField .msg.warn{color:#b3261e;font-weight:600}" +
      "#qsField button{height:36px;padding:0 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;font:600 14px system-ui,sans-serif;cursor:pointer}" +
      "#qsField button.main{background:#b3261e;border-color:#b3261e;color:#fff}#qsField button.blue{background:#1d4ed8;border-color:#1d4ed8;color:#fff}" +
      "#qsField button:disabled{opacity:.45}#qsField button.rec{background:#b3261e;color:#fff;border-color:#b3261e}" +
      "#qsField .media{display:flex;gap:8px;flex-wrap:wrap;margin:6px 0}" +
      "#qsField .media .ph{position:relative;width:84px;height:84px;border-radius:8px;overflow:hidden;background:#eef0f2}" +
      "#qsField .media .ph img{width:100%;height:100%;object-fit:cover;display:block;cursor:pointer}" +
      "#qsField .media .ph button{position:absolute;top:2px;right:2px;height:22px;width:22px;padding:0;border-radius:999px;font-size:12px;line-height:20px}" +
      "#qsField .vn{display:flex;gap:8px;align-items:center;margin:4px 0}#qsField .vn audio{flex:1;min-width:0;height:36px}" +
      "#qsField .row{display:flex;gap:10px;align-items:flex-start;padding:10px 0;border-top:1px solid #eef0f2}" +
      "#qsField .row .w{flex:1;min-width:0}#qsField .row .q{color:#5f6470;font-size:12.5px}" +
      "#qsField .row .late{color:#b3261e;font-weight:600}#qsField .row .acts{display:flex;gap:6px;flex-wrap:wrap;margin-top:6px}" +
      "#qsField .row .acts button{height:30px;border-radius:999px;font-size:13px}" +
      "#qsField .thumbs{display:flex;gap:6px;margin-top:6px;flex-wrap:wrap}#qsField .thumbs img{width:64px;height:64px;object-fit:cover;border-radius:6px;cursor:pointer}" +
      "#qsField .chips{display:flex;gap:6px;flex-wrap:wrap;margin:4px 0 8px}#qsField .chips button{border-radius:999px;height:30px}" +
      "#qsField .chips button.on{background:#16181d;color:#fff;border-color:#16181d}" +
      "#qsField .ck{padding:8px 0;border-top:1px solid #eef0f2}#qsField .ck .t{font-weight:600}" +
      "#qsField .ck .chips{margin:6px 0 4px}#qsField .ck .chips button.on.fail{background:#b3261e;border-color:#b3261e}" +
      "#qsField .ck .chips button.on.pass{background:#15803d;border-color:#15803d}" +
      "#qsField .st-failed{color:#b3261e;font-weight:600}#qsField .st-passed{color:#15803d;font-weight:600}" +
      "#qsField .walk{display:flex;gap:12px;height:100%}#qsField .walk .list{width:240px;flex:none;overflow:auto}" +
      "#qsField .walk .list .sp{padding:8px;border-radius:8px;cursor:pointer}#qsField .walk .list .sp.on{background:#e8efff}" +
      "#qsField .walk .vw{flex:1;display:flex;flex-direction:column;min-width:0}" +
      "#qsField .walk .cv{flex:1;display:flex;gap:6px;min-height:200px}" +
      "#qsField .walk canvas{flex:1;min-width:0;width:100%;height:100%;background:#18191c;border-radius:8px;touch-action:none;cursor:grab}" +
      "#qsField .walk .bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0}" +
      "#qsField .walk .bar select{width:auto;min-width:140px}" +
      "#qsField .ln .lnrow{display:flex;gap:8px;flex-wrap:wrap;align-items:flex-end;padding:6px 0;border-bottom:1px dashed #e5e7eb}" +
      "#qsField .ln label{font-weight:500;font-size:12px;margin:0 0 2px;color:#5f6470}#qsField label.sm{font-weight:500;font-size:12px;margin:0 0 2px;color:#5f6470}" +
      "#qsField .ln .lnx{flex:none}#qsField .lnadd{margin-top:6px;height:32px;border-style:dashed}" +
      "#qsField .two.wx{flex-wrap:wrap}#qsField .two.wx>div{flex:1 1 90px}" +
      "#qsField .aiofr{margin:8px 0;padding:10px 12px;border:1px solid #9fc9c2;border-left:5px solid #0e6a60;border-radius:8px;background:#f4faf9}" +
      "#qsField .aiofr .aiv{margin:6px 0}#qsField .aiofr .sm{font-size:12px;color:#5f6470;display:block}#qsField .aiofr p.sm{margin:6px 0 0}" +
      "#qsField .thumbs.have .ph{position:relative}#qsField .thumbs.have .ph button{position:absolute;top:2px;right:2px;height:22px;width:22px;min-height:0;min-width:0;padding:0;border-radius:999px;font-size:12px}" +
      "#qsFieldPick{position:fixed;z-index:199500;background:#fff;border:1px solid #d1d5db;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.2);padding:4px;min-width:200px}" +
      "#qsFieldPick button{display:block;width:100%;text-align:left;border:none;background:none;padding:9px 14px;font:14px system-ui,sans-serif;cursor:pointer;border-radius:6px;color:#16181d}" +
      "#qsFieldPick button:hover{background:#f1f3f5}" +
      "#qsFieldView{position:fixed;inset:0;z-index:201000;background:rgba(0,0,0,.9);display:flex;align-items:center;justify-content:center}" +
      "#qsFieldView img{max-width:96vw;max-height:92vh}" +
      "#qsField .media .ph button.mk{right:auto;left:2px}" +
      "#qsMarkup{position:fixed;inset:0;z-index:202000;background:#20242a;display:flex;flex-direction:column;font:14px system-ui,-apple-system,'Segoe UI',sans-serif}" +
      "#qsMarkup .bar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;padding:8px 10px;padding-top:max(8px,env(safe-area-inset-top));background:#fff}" +
      "#qsMarkup .bar button{height:36px;padding:0 12px;border:1px solid #d1d5db;border-radius:8px;background:#fff;color:#16181d;font:600 14px system-ui,sans-serif;cursor:pointer}" +
      "#qsMarkup .bar button.on{background:#16181d;color:#fff;border-color:#16181d}" +
      "#qsMarkup .bar button.sw{width:32px;height:32px;padding:0;border-radius:999px;border:2px solid #9aa0a6}" +
      "#qsMarkup .bar button.sw.on{outline:3px solid #1d4ed8;outline-offset:1px}" +
      "#qsMarkup .bar button.main{background:#b3261e;border-color:#b3261e;color:#fff}" +
      "#qsMarkup .bar input{height:34px;border:1px solid #d1d5db;border-radius:8px;padding:0 8px;font:15px system-ui,sans-serif;width:150px}" +
      "#qsMarkup .bar .sp{flex:1}#qsMarkup .stage{flex:1;position:relative;min-height:0}" +
      "#qsMarkup canvas{position:absolute;touch-action:none;cursor:crosshair}" +
      "#qsMarkup .hint{color:#dfe3e8;font-size:13px;padding:6px 12px;padding-bottom:max(6px,env(safe-area-inset-bottom))}" +
      "@media (pointer:coarse){#qsMarkup .bar button{min-height:44px;min-width:44px}#qsMarkup .bar button.sw{width:40px;height:40px;min-width:40px;min-height:40px}}" +
      "@media (max-width:700px){#qsField .box,#qsField .box.wide{width:100vw;max-height:100vh;height:100vh;border-radius:0}" +
      "#qsFieldBanner{top:auto;bottom:96px}#qsField .walk{flex-direction:column}#qsField .walk .list{width:auto;max-height:120px}" +
      "#qsField .walk .cv{flex-direction:column}}" +
      "@media (pointer:coarse){#qsField button{min-height:44px;min-width:44px;font-size:15px}#qsFieldBanner button{min-height:40px}" +
      "#qsFieldPick button{min-height:44px}}" +
      // the iPad's top row is full: there Field is in the >> menu
      "html body.qsTablet #qsWebField{display:none!important}" +
      ".qsFieldMenu span{padding-inline-start:4px}" +
      "@media (max-width: 1199px){html body:not(.qsPhone) #qsWebField{display:none!important}}";
    document.head.appendChild(s);
  }

  // ---- placing --------------------------------------------------------------
  function pageAt(target) {
    const div = target && target.closest && target.closest("#viewerContainer .page");
    if (!div) return null;
    const n = parseInt(div.dataset.pageNumber, 10);
    return Number.isFinite(n) ? { div, n } : null;
  }

  function pdfPoint(hit, x, y) {
    const pv = app().pdfViewer.getPageView(hit.n - 1);
    const area = hit.div.querySelector(".canvasWrapper") || hit.div;
    const r = area.getBoundingClientRect();
    return pv.viewport.convertToPdfPoint(x - r.left, y - r.top);
  }

  function note(t) {
    const n = document.createElement("div");
    n.id = "qsFieldBanner";
    n.textContent = t;
    n.style.padding = "8px 16px";
    document.body.appendChild(n);
    setTimeout(() => n.remove(), 3200);
  }

  function startPlacing(kind) {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    closePick();
    if (window.QSEdit && window.QSEdit.tool && window.QSEdit.tool() && window.QSEdit.setTool) window.QSEdit.setTool(null);
    stopPlacing();
    placing = kind;
    document.body.classList.add("qsFieldPlacing");
    banner = document.createElement("div");
    banner.id = "qsFieldBanner";
    if (kind === "punch") banner.className = "punch";
    banner.setAttribute("role", "status");
    banner.innerHTML = "<span>" + (kind === "punch" ? "Tap the drawing where the problem is" :
      "Tap the drawing where the 360 photo was taken") + "</span><button type='button'>Cancel</button>";
    banner.querySelector("button").onclick = stopPlacing;
    document.body.appendChild(banner);
  }

  function stopPlacing() {
    placing = null;
    document.body.classList.remove("qsFieldPlacing");
    if (banner) { banner.remove(); banner = null; }
  }

  function hook() {
    const vc = document.getElementById("viewerContainer");
    if (!vc || vc.dataset.qsField) return;
    vc.dataset.qsField = "1";
    vc.addEventListener("click", (e) => {
      if (!placing) return;
      const hit = pageAt(e.target);
      if (!hit) return;
      e.preventDefault(); e.stopPropagation();
      const pt = pdfPoint(hit, e.clientX, e.clientY), kind = placing;
      stopPlacing();
      if (kind === "punch") punchForm(hit.n - 1, pt); else pano(hit.n - 1, pt);
    }, true);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") { closePick(); if (placing) stopPlacing(); } });
    document.addEventListener("pointerdown", (e) => { if (pick && !pick.contains(e.target)) closePick(); }, true);
  }

  // the drawing's right-click / held-finger menu (web-rfipin.js) gets
  // New Punch Item Here and Add 360 Photo Here
  window.QSPinMenuItems = window.QSPinMenuItems || [];
  window.QSPinMenuItems.push(
    { label: "New Punch Item Here…", fn: (pno, pt) => punchForm(pno, pt) },
    { label: "Add 360 Photo Here…", fn: (pno, pt) => pano(pno, pt) });

  // ---- the engine -----------------------------------------------------------
  async function jobBytes() {
    const a = app();
    return window.QSJobs ? (await window.QSJobs.jobBytes(a)).bytes : await a.pdfDocument.saveDocument();
  }

  async function call(name, args, say, extra) {
    await window.QSPy.ready(say);
    const bytes = await jobBytes();
    await new Promise((r) => setTimeout(r, 30));
    return window.QSPy.call(name, Object.assign({ path: JOB }, args), Object.assign({ [JOB]: bytes }, extra || {}));
  }

  async function reload(pno) {
    const next = await window.QSPy.readFile(NEXT);
    if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(next);
    if (Number.isInteger(pno)) { try { app().page = pno + 1; } catch (e) { /* stays */ } }
  }

  async function mediaBytes(sha) {
    const out = "/job/media-" + sha.slice(0, 16);
    await call("punch_media", { sha, out });
    return window.QSPy.readFile(out);
  }

  // a photo, upright and at most `side` px (the browser turns it by its
  // EXIF the way it shows it), as JPEG bytes
  function shrink(file, side, q) {
    return new Promise((ok, bad) => {
      const img = new Image(), u = URL.createObjectURL(file);
      img.onload = () => {
        const k = Math.min(1, side / Math.max(img.naturalWidth, img.naturalHeight));
        const c = document.createElement("canvas");
        c.width = Math.max(1, Math.round(img.naturalWidth * k)); c.height = Math.max(1, Math.round(img.naturalHeight * k));
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        URL.revokeObjectURL(u);
        c.toBlob((b) => { if (!b) return bad(new Error("That picture couldn't be read.")); b.arrayBuffer().then((a) => ok(new Uint8Array(a))); }, "image/jpeg", q || 0.85);
      };
      img.onerror = () => { URL.revokeObjectURL(u); bad(new Error("That picture couldn't be read (" + (file.name || "photo") + ").")); };
      img.src = u;
    });
  }

  function dialog(html, wide) {
    if (box) box.remove();
    box = document.createElement("div");
    box.id = "qsField";
    box.innerHTML = "<div class='box" + (wide ? " wide" : "") + "' role='dialog' aria-modal='true'>" + html + "</div>";
    box.addEventListener("click", (e) => { if (e.target === box && !busy) close(); });
    document.body.appendChild(box);
    return box;
  }

  function close() { stopRec(); if (box) { box.remove(); box = null; } freeUrls(); }

  function msgOf(d) {
    return (t, warn) => { const m = d.querySelector(".msg"); if (m) { m.textContent = t || ""; m.classList.toggle("warn", !!warn); } };
  }

  function lockAll(d, on) { d.querySelectorAll("button,input,select,textarea").forEach((b) => { b.disabled = on; }); }

  // ---- Mark Up Photo (Dec 23): arrows, circles, boxes, pen and words drawn
  // on a photo before it is saved; the marks are burned into a new JPEG.
  // Marks are kept in photo pixels, so line width follows the photo's size.
  const MK_TOOLS = [["pen", "Pen"], ["arrow", "Arrow"], ["circle", "Circle"], ["box", "Box"], ["text", "Text"]];
  const MK_COLORS = [["Red", "#e0201b"], ["Yellow", "#ffd60a"], ["Black", "#111111"], ["White", "#ffffff"]];
  function mkWidth(w, h) { return Math.max(3, Math.max(w, h) / 160); }
  function mkPaint(g, w, h, marks) {
    const lw = mkWidth(w, h);
    g.lineCap = "round"; g.lineJoin = "round"; g.lineWidth = lw;
    for (const m of marks) {
      const p = m.pts; if (!p.length) continue;
      g.strokeStyle = g.fillStyle = m.color;
      const a = p[0], b = p[p.length - 1];
      if (m.kind === "pen") {
        g.beginPath(); g.moveTo(a[0], a[1]);
        if (p.length === 1) g.lineTo(a[0] + 0.1, a[1]);
        for (const q of p.slice(1)) g.lineTo(q[0], q[1]);
        g.stroke();
      } else if (m.kind === "arrow") {
        g.beginPath(); g.moveTo(a[0], a[1]); g.lineTo(b[0], b[1]); g.stroke();
        const ang = Math.atan2(b[1] - a[1], b[0] - a[0]), sz = lw * 5;
        g.beginPath(); g.moveTo(b[0], b[1]);
        for (const dd of [2.6, -2.6]) g.lineTo(b[0] - sz * Math.cos(ang + dd / 6), b[1] - sz * Math.sin(ang + dd / 6));
        g.closePath(); g.fill(); g.stroke();
      } else if (m.kind === "circle") {
        g.beginPath();
        g.ellipse((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, Math.abs(b[0] - a[0]) / 2, Math.abs(b[1] - a[1]) / 2, 0, 0, Math.PI * 2);
        g.stroke();
      } else if (m.kind === "box") {
        g.strokeRect(Math.min(a[0], b[0]), Math.min(a[1], b[1]), Math.abs(b[0] - a[0]), Math.abs(b[1] - a[1]));
      } else if (m.kind === "text" && m.text) {
        g.font = "bold " + Math.round(lw * 7) + "px system-ui,-apple-system,'Segoe UI',sans-serif";
        g.textBaseline = "alphabetic";
        const light = ["#ffffff", "#ffd60a"].includes(m.color);
        g.lineWidth = lw / 1.5; g.strokeStyle = light ? "#000" : "#fff";
        g.strokeText(m.text, a[0], a[1]); g.fillText(m.text, a[0], a[1]);
        g.lineWidth = lw;
      }
    }
  }
  function markUp(bytes, done, say) {
    const img = new Image(), url = blobUrl(bytes, "image/jpeg");
    img.onerror = () => say("That picture couldn't be read.", true);
    img.onload = () => {
      const W = img.naturalWidth, H = img.naturalHeight, marks = [];
      let tool = "arrow", color = MK_COLORS[0][1], cur = null;
      const v = document.createElement("div");
      v.id = "qsMarkup";
      v.innerHTML = "<div class='bar'>" +
        MK_TOOLS.map(([k, l]) => "<button type='button' data-t='" + k + "'>" + l + "</button>").join("") +
        "<input type='text' class='words' placeholder='Words to place' aria-label='Words to place' hidden>" +
        MK_COLORS.map(([n, c]) => "<button type='button' class='sw' data-c='" + c + "' aria-label='" + n + "' title='" + n + "' style='background:" + c + "'></button>").join("") +
        "<button type='button' data-a='undo'>Undo</button><span class='sp'></span>" +
        "<button type='button' data-a='cancel'>Cancel</button><button type='button' class='main' data-a='done'>Done</button></div>" +
        "<div class='stage'><canvas></canvas></div><div class='hint'>Drag on the photo to draw. Text: type the words, then tap where they go.</div>";
      document.body.appendChild(v);
      const q = (x) => v.querySelector(x), cv = q("canvas"), stage = q(".stage"), words = q(".words");
      let k = 1;
      const fit = () => {
        const sw = stage.clientWidth, sh = stage.clientHeight;
        k = Math.min(sw / W, sh / H);
        const dpr = window.devicePixelRatio || 1;
        cv.style.width = Math.round(W * k) + "px"; cv.style.height = Math.round(H * k) + "px";
        cv.style.left = Math.round((sw - W * k) / 2) + "px"; cv.style.top = Math.round((sh - H * k) / 2) + "px";
        cv.width = Math.round(W * k * dpr); cv.height = Math.round(H * k * dpr);
        paint();
      };
      const paint = () => {
        const g = cv.getContext("2d"), s = cv.width / W;
        g.setTransform(s, 0, 0, s, 0, 0);
        g.drawImage(img, 0, 0, W, H);
        mkPaint(g, W, H, cur ? marks.concat([cur]) : marks);
      };
      const sync = () => {
        v.querySelectorAll("[data-t]").forEach((b) => b.classList.toggle("on", b.dataset.t === tool));
        v.querySelectorAll("[data-c]").forEach((b) => b.classList.toggle("on", b.dataset.c === color));
        words.hidden = tool !== "text";
        q("[data-a=undo]").disabled = !marks.length;
      };
      const at = (e) => {
        const r = cv.getBoundingClientRect();
        return [Math.round(Math.min(Math.max((e.clientX - r.left) / k, 0), W) * 10) / 10,
          Math.round(Math.min(Math.max((e.clientY - r.top) / k, 0), H) * 10) / 10];
      };
      v.querySelectorAll("[data-t]").forEach((b) => { b.onclick = () => { tool = b.dataset.t; sync(); if (tool === "text") words.focus(); }; });
      v.querySelectorAll("[data-c]").forEach((b) => { b.onclick = () => { color = b.dataset.c; sync(); }; });
      q("[data-a=undo]").onclick = () => { marks.pop(); sync(); paint(); };
      const shut = () => { window.removeEventListener("resize", fit); v.remove(); URL.revokeObjectURL(url); };
      q("[data-a=cancel]").onclick = shut;
      q("[data-a=done]").onclick = () => {
        if (!marks.length) { shut(); return; }
        const c = document.createElement("canvas"); c.width = W; c.height = H;
        const g = c.getContext("2d"); g.drawImage(img, 0, 0); mkPaint(g, W, H, marks);
        c.toBlob((b) => {
          if (!b) { say("The marked-up photo couldn't be made.", true); return; }
          b.arrayBuffer().then((a) => { shut(); done(new Uint8Array(a)); });
        }, "image/jpeg", 0.88);
      };
      cv.addEventListener("pointerdown", (e) => {
        e.preventDefault();
        const p = at(e);
        if (tool === "text") {
          const t = words.value.trim();
          if (!t) { words.focus(); say("Type the words first, then tap the photo.", true); return; }
          marks.push({ kind: "text", color, pts: [p], text: t }); sync(); paint(); return;
        }
        cur = { kind: tool, color, pts: tool === "pen" ? [p] : [p, p] };
        try { cv.setPointerCapture(e.pointerId); } catch (err) { /* old browser */ }
        paint();
      });
      cv.addEventListener("pointermove", (e) => {
        if (!cur) return;
        const p = at(e);
        if (cur.kind === "pen") cur.pts.push(p); else cur.pts[1] = p;
        paint();
      });
      const up = () => {
        if (!cur) return;
        const a = cur.pts[0], b = cur.pts[cur.pts.length - 1];
        if (cur.kind === "pen" || Math.abs(a[0] - b[0]) + Math.abs(a[1] - b[1]) >= 4) marks.push(cur);
        cur = null; sync(); paint();
      };
      cv.addEventListener("pointerup", up); cv.addEventListener("pointercancel", up);
      window.addEventListener("resize", fit);
      window.QSMarkup = { marks: () => marks.length };
      sync(); fit();
    };
    img.src = url;
  }

  function viewPhoto(src) {
    const v = document.createElement("div");
    v.id = "qsFieldView";
    v.innerHTML = "<img alt=''>";
    v.querySelector("img").src = src;
    v.onclick = () => v.remove();
    document.body.appendChild(v);
  }

  // ---- voice notes ------------------------------------------------------------
  let rec = null;
  function stopRec() { if (rec && rec.mr && rec.mr.state !== "inactive") { try { rec.mr.stop(); } catch (e) { /* gone */ } } }

  function recMime() {
    if (!window.MediaRecorder) return null;
    for (const m of ["audio/mp4", "audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus"]) {
      try { if (MediaRecorder.isTypeSupported(m)) return m; } catch (e) { /* next */ }
    }
    return "";
  }

  async function record(btn, onDone, say) {
    if (rec) { stopRec(); return; }
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || recMime() === null) {
      say("This browser can't record sound. Add a voice note recorded in another app with Add sound file.", true);
      return;
    }
    let stream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
    catch (e) { say("The microphone couldn't be used: " + (e && e.message ? e.message : "allow it for this page") + ".", true); return; }
    const mime = recMime();
    const mr = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined);
    const parts = [], t0 = Date.now();
    rec = { mr };
    const label = btn.textContent;
    btn.classList.add("rec");
    const tick = setInterval(() => {
      const s = Math.round((Date.now() - t0) / 1000);
      btn.textContent = "■ Stop " + Math.floor(s / 60) + ":" + String(s % 60).padStart(2, "0");
      if (s >= 300) stopRec();
    }, 250);
    mr.ondataavailable = (e) => { if (e.data && e.data.size) parts.push(e.data); };
    mr.onstop = async () => {
      clearInterval(tick);
      stream.getTracks().forEach((t) => t.stop());
      btn.classList.remove("rec"); btn.textContent = label;
      rec = null;
      const blob = new Blob(parts, { type: (mr.mimeType || mime || "audio/webm").split(";")[0] });
      if (!blob.size) { say("Nothing was recorded.", true); return; }
      onDone({ bytes: new Uint8Array(await blob.arrayBuffer()), mime: blob.type, secs: Math.round((Date.now() - t0) / 100) / 10 });
    };
    mr.start(1000);
    say("Recording… tap Stop when you're done.");
  }

  // the photos and voice notes picked for an item (before it is saved)
  function mediaPicker(d, say) {
    const st = { photos: [], voice: [] };
    const draw = () => {
      d.querySelector(".media").innerHTML = st.photos.map((p, i) =>
        "<div class='ph'><img alt='' src='" + p.url + "' data-i='" + i + "'><button type='button' class='mk' data-m='" + i + "' aria-label='Mark Up' title='Mark Up'>✎</button>" +
        "<button type='button' data-x='" + i + "' aria-label='Remove'>✕</button></div>").join("");
      d.querySelector(".vns").innerHTML = st.voice.map((v, i) =>
        "<div class='vn'><audio controls src='" + v.url + "'></audio><button type='button' data-v='" + i + "'>Remove</button></div>").join("");
      d.querySelectorAll(".media img").forEach((im) => { im.onclick = () => viewPhoto(im.src); });
      d.querySelectorAll(".media button[data-x]").forEach((b) => { b.onclick = () => { st.photos.splice(+b.dataset.x, 1); draw(); }; });
      d.querySelectorAll(".media button[data-m]").forEach((b) => {
        b.onclick = () => markUp(st.photos[+b.dataset.m].bytes, (out) => {
          const ph = st.photos[+b.dataset.m];
          ph.bytes = out; ph.name = "marked-up.jpg"; ph.url = blobUrl(out, "image/jpeg"); draw(); say("Photo marked up.");
        }, say);
      });
      d.querySelectorAll(".vns button[data-v]").forEach((b) => { b.onclick = () => { st.voice.splice(+b.dataset.v, 1); draw(); }; });
    };
    const cam = d.querySelector(".cam"), pick = d.querySelector(".pickph"), snd = d.querySelector(".pickvn");
    d.querySelector("[data-a=photo]").onclick = () => cam.click();
    d.querySelector("[data-a=library]").onclick = () => pick.click();
    const take = async (inp) => {
      for (const f of inp.files) {
        if (st.photos.length >= 24) break;
        try { const b = await shrink(f, PHOTO_SIDE); st.photos.push({ bytes: b, name: f.name || "photo.jpg", url: blobUrl(b, "image/jpeg") }); }
        catch (e) { say(e.message, true); }
      }
      inp.value = ""; draw();
    };
    cam.onchange = () => take(cam); pick.onchange = () => take(pick);
    d.querySelector("[data-a=voice]").onclick = (e) => record(e.currentTarget, (v) => {
      v.url = blobUrl(v.bytes, v.mime); st.voice.push(v); draw(); say("Voice note added (" + v.secs + " s).");
    }, say);
    d.querySelector("[data-a=sound]").onclick = () => snd.click();
    snd.onchange = async () => {
      for (const f of snd.files) {
        const b = new Uint8Array(await f.arrayBuffer());
        st.voice.push({ bytes: b, mime: f.type || "", secs: 0, url: blobUrl(b, f.type || "audio/mp4") });
      }
      snd.value = ""; draw();
    };
    // files for the engine: {photos, voice, files}
    st.files = () => {
      const files = {}, photos = [], voice = [];
      st.photos.forEach((p, i) => { const f = "/job/ph" + i + ".jpg"; files[f] = p.bytes; photos.push({ file: f, name: p.name }); });
      st.voice.forEach((v, i) => { const f = "/job/vn" + i; files[f] = v.bytes; voice.push({ file: f, mime: v.mime, secs: v.secs }); });
      return { files, photos, voice };
    };
    draw();
    return st;
  }

  const MEDIA_HTML =
    "<label>Photos and voice notes</label><div class='media'></div><div class='vns'></div>" +
    "<div class='two' style='flex-wrap:wrap'><button type='button' data-a='photo'>📷 Take photo</button>" +
    "<button type='button' data-a='library'>Add photos</button><button type='button' data-a='voice'>🎤 Voice note</button>" +
    "<button type='button' data-a='sound'>Add sound file</button></div>" +
    "<input type='file' class='cam' accept='image/*' capture='environment' multiple hidden>" +
    "<input type='file' class='pickph' accept='image/*' multiple hidden>" +
    "<input type='file' class='pickvn' accept='audio/*,.m4a,.webm,.ogg,.mp3,.wav' hidden>";

  // ---- New Punch Item Here ------------------------------------------------------
  // The AI's wording shown beside what was typed: Use This puts it in
  // the box, Keep Mine leaves the box as it was (Dec 22).
  function offer(wrap, rows, d, say) {
    if (!wrap) return;
    wrap.innerHTML = "<div class='aiofr'><b>The AI's wording</b>" + rows.map(([t, v], i) => "<div class='aiv'><span class='sm'>" + esc(t) +
      "</span><div data-i='" + i + "'>" + esc(v).replace(/\n/g, "<br>") + "</div></div>").join("") +
      "<div class='two'><button type='button' class='main' data-o='use'>Use This</button><button type='button' data-o='keep'>Keep Mine</button></div>" +
      "<p class='sm'>Read it first. The AI isn't allowed to add a number, and QuantiSheet checked.</p></div>";
    wrap.querySelector("[data-o=use]").onclick = () => {
      rows.forEach(([, v, sel]) => { const el = d.querySelector(sel); if (el) el.value = v; });
      wrap.innerHTML = ""; say("The AI's wording is in. Change anything you like, then save.");
    };
    wrap.querySelector("[data-o=keep]").onclick = () => { wrap.innerHTML = ""; say("Kept your own wording."); };
    say("Here's the AI's wording. Use it or keep yours.");
  }

  function punchForm(pno, pt) {
    const d = dialog(
      "<div class='hd'><b>New Punch Item Here</b><div class='sub'>Page " + (pno + 1) +
      " - a pin goes on the spot you picked, with the photos and voice notes</div></div>" +
      "<div class='bd'><label for='qsFdD'>What needs fixing</label><textarea id='qsFdD' placeholder='e.g. Cracked tile at the shower curb'></textarea>" +
      (window.QSAI ? "<div class='two'><button type='button' data-a='ai'>Word It with AI</button></div><div class='aiwrap'></div>" : "") +
      "<div class='two'><div><label for='qsFdL'>Location</label><input id='qsFdL' placeholder='Room 204, north wall'></div>" +
      "<div><label for='qsFdT'>Trade</label><input id='qsFdT' placeholder='Tile'></div></div>" +
      "<div class='two'><div><label for='qsFdA'>Assigned to (sub)</label><input id='qsFdA' list='qsFdSubs' placeholder='Who fixes it'><datalist id='qsFdSubs'></datalist></div>" +
      "<div><label for='qsFdDue'>Due</label><input id='qsFdDue' type='date'></div></div>" +
      "<label for='qsFdP'>Priority</label><select id='qsFdP'><option value='low'>Low</option><option value='normal' selected>Normal</option>" +
      "<option value='high'>High</option><option value='safety'>Safety</option></select>" + MEDIA_HTML + "</div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='cancel'>Cancel</button>" +
      "<button type='button' class='main' data-a='add'>Add Punch Item</button></div>");
    const say = msgOf(d);
    const media = mediaPicker(d, say);
    d.querySelector("[data-a=cancel]").onclick = () => { if (!busy) close(); };
    setTimeout(() => d.querySelector("#qsFdD").focus(), 30);
    // Word It with AI (Dec 22, web-ai.js): one clear line and a trade, from
    // the person's own Cloud AI; nothing changes until they tap Use This
    const aiB = d.querySelector("[data-a=ai]");
    if (aiB) aiB.onclick = async () => {
      if (busy) return;
      const fields = { description: d.querySelector("#qsFdD").value.trim(), location: d.querySelector("#qsFdL").value.trim(),
                       trade: d.querySelector("#qsFdT").value.trim() };
      if (!fields.description) { say("Say what needs fixing first.", true); return; }
      busy = true; aiB.disabled = true;
      try {
        const r = await window.QSAI.run((n, a) => call(n, a), "ai_punch_prompt", "ai_punch_check", { fields }, say);
        if (r) offer(d.querySelector(".aiwrap"), [["What needs fixing", r.fields.description, "#qsFdD"]].concat(
          !fields.trade && r.fields.trade ? [["Trade", r.fields.trade, "#qsFdT"]] : []), d, say);
      } catch (e) { say("That didn't work: " + (e && e.message), true); }
      busy = false; aiB.disabled = false;
    };
    // the subs already on the list, for Assigned to
    call("punch_list", {}).then((got) => {
      const subs = [...new Set((got.items || []).map((x) => x.assignee).filter(Boolean))];
      const dl = d.querySelector("#qsFdSubs"); if (dl) dl.innerHTML = subs.map((s) => "<option value='" + esc(s) + "'>").join("");
    }).catch(() => null);
    d.querySelector("[data-a=add]").onclick = async () => {
      if (busy) return;
      const fields = { description: d.querySelector("#qsFdD").value.trim(), location: d.querySelector("#qsFdL").value.trim(),
                       trade: d.querySelector("#qsFdT").value.trim(), assignee: d.querySelector("#qsFdA").value.trim(),
                       due: d.querySelector("#qsFdDue").value, priority: d.querySelector("#qsFdP").value };
      if (!fields.description) { say("Say what needs fixing.", true); return; }
      stopRec();
      busy = true; lockAll(d, true);
      try {
        const m = media.files();
        const got = await call("punch_pin", { out: NEXT, page: pno, x: pt[0], y: pt[1], fields, photos: m.photos, voice: m.voice }, say, m.files);
        say("Adding the pin…");
        await reload(pno);
        busy = false; close();
        note(got.id + " pinned on " + (got.sheet || "page " + (pno + 1)) + ". Save PDF keeps it.");
        document.dispatchEvent(new CustomEvent("qspunchpinned", { detail: got }));
      } catch (e) {
        console.error("punch pin:", e, e && e.trace);
        busy = false; lockAll(d, false);
        say("That didn't work: " + (e && e.message), true);
      }
    };
  }

  // ---- the punch list ------------------------------------------------------------
  const STATUS = { open: "Open", ready: "Ready for review", closed: "Closed", void: "Void" };
  async function list(filter) {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    filter = filter || "active";
    const d = dialog("<div class='hd'><b>Punch List</b><div class='sub'>The job's punch list, kept inside the PDF (the desktop's " +
      "Punch List shows the same one)</div></div><div class='bd'><div class='chips'>" +
      [["active", "Open and ready"], ["all", "All"], ["open", "Open"], ["ready", "Ready for review"], ["closed", "Closed"]].map(([k, t]) =>
        "<button type='button' data-f='" + k + "' class='" + (k === filter ? "on" : "") + "'>" + t + "</button>").join("") +
      "</div><div class='items'><p class='msg'>Reading…</p></div></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='reply'>Import Reply</button>" +
      "<button type='button' data-a='packet'>Sub Packet</button><button type='button' data-x='pdf'>PDF</button>" +
      "<button type='button' data-x='xlsx'>Excel</button><button type='button' data-a='new'>New Punch Item Here</button>" +
      "<button type='button' data-a='close'>Close</button></div><input type='file' class='rep' accept='.qspunch,application/octet-stream' hidden>");
    const say = msgOf(d);
    d.querySelector("[data-a=close]").onclick = close;
    d.querySelector("[data-a=new]").onclick = () => { close(); startPlacing("punch"); };
    d.querySelector("[data-a=packet]").onclick = () => packet();
    // the whole punch list as a PDF report or an Excel workbook (the
    // desktop's Punch List > PDF / Excel)
    d.querySelectorAll("[data-x]").forEach((b) => {
      b.onclick = async () => {
        const kind = b.dataset.x, out = "/job/punch." + kind;
        busy = true; lockAll(d, true);
        try {
          const r = await call("punch_export", { out, kind }, say);
          const bytes = await window.QSPy.readFile(out);
          const type = kind === "pdf" ? "application/pdf" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
          const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([bytes], { type }));
          a.download = "Punch List." + kind; document.body.appendChild(a); a.click(); a.remove();
          setTimeout(() => URL.revokeObjectURL(a.href), 4000);
          say("Saved Punch List." + kind + " (" + r.items + " item(s)).");
        } catch (e) { say("That didn't work: " + (e && e.message), true); }
        busy = false; lockAll(d, false);
      };
    });
    const rep = d.querySelector(".rep");
    d.querySelector("[data-a=reply]").onclick = () => rep.click();
    rep.onchange = async () => {
      const f = rep.files[0]; if (!f) return;
      busy = true;
      try {
        const got = await call("punch_reply", { out: NEXT, reply: "/job/reply.qspunch" }, say, { "/job/reply.qspunch": new Uint8Array(await f.arrayBuffer()) });
        await reload();
        busy = false;
        list(filter).then(() => note(got.sub + ": " + got.items + " answer(s), " + got.done + " marked done. Save PDF keeps them."));
      } catch (e) { busy = false; say("That didn't work: " + (e && e.message), true); }
    };
    d.querySelectorAll("[data-f]").forEach((b) => { b.onclick = () => list(b.dataset.f); });
    const body = d.querySelector(".items");
    let got;
    try { got = await call("punch_list", {}, (t) => { body.firstChild.textContent = t || "Reading…"; }); }
    catch (e) { body.innerHTML = "<p class='msg warn'>That didn't work: " + esc(e && e.message) + "</p>"; return; }
    if (!box || box !== d) return;
    const rows = (got.items || []).filter((it) => filter === "all" || (filter === "active" ? ["open", "ready"].includes(it.status) : it.status === filter));
    const s = got.summary || { by_status: {} };
    say("Open " + (s.by_status.open || 0) + " · Ready " + (s.by_status.ready || 0) + " · Closed " + (s.by_status.closed || 0) + (s.overdue ? " · Overdue " + s.overdue : ""));
    body.innerHTML = rows.length ? rows.map((it, i) => {
      const last = (it.replies || []).slice(-1)[0];
      return "<div class='row'><div class='w'><b>" + esc(it.id) + "</b> " + esc(it.description) +
        "<div class='q'>" + esc([it.sheet || (Number.isInteger(it.page) ? "page " + (it.page + 1) : ""), it.location, it.trade, it.assignee,
          STATUS[it.status], it.due ? "due " + it.due : ""].filter(Boolean).join(" · ")) +
        (it.overdue ? " <span class='late'>Overdue</span>" : "") + "</div>" +
        (last ? "<div class='q'>" + esc((last.who || "Sub") + (last.done ? " says it's done" : " replied") + (last.note ? ": " + last.note : "")) + "</div>" : "") +
        "<div class='thumbs' data-i='" + i + "'></div>" +
        "<div class='acts'>" + (Number.isInteger(it.page) ? "<button type='button' data-go='" + i + "'>Go to</button>" : "") +
        (it.status === "open" ? "<button type='button' data-st='ready' data-i='" + i + "'>Ready for review</button>" : "") +
        (["open", "ready"].includes(it.status) ? "<button type='button' data-st='closed' data-i='" + i + "'>Close (verified)</button>" : "") +
        (["ready", "closed", "void"].includes(it.status) ? "<button type='button' data-st='open' data-i='" + i + "'>Reopen</button>" : "") +
        "<button type='button' data-add='" + i + "'>Add photo / note</button></div></div></div>";
    }).join("") : "<p>No punch items here yet. New Punch Item Here puts one on the drawing.</p>";
    body.querySelectorAll("[data-go]").forEach((b) => { b.onclick = () => { const it = rows[+b.dataset.go]; close(); app().page = it.page + 1; }; });
    body.querySelectorAll("[data-st]").forEach((b) => {
      b.onclick = async () => {
        const it = rows[+b.dataset.i]; busy = true; lockAll(d, true);
        try { await call("punch_status", { out: NEXT, pid: it.id, status: b.dataset.st }, say); await reload(); busy = false; list(filter); }
        catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
      };
    });
    body.querySelectorAll("[data-add]").forEach((b) => { b.onclick = () => addMedia(rows[+b.dataset.add], filter); });
    // the photos and voice notes, read out of the PDF one by one
    for (let i = 0; i < rows.length; i++) {
      const it = rows[i], th = body.querySelector(".thumbs[data-i='" + i + "']");
      for (const p of it.photos || []) {
        if (!box || box !== d) return;
        try {
          const u = blobUrl(await mediaBytes(p.sha), p.mime || "image/jpeg");
          const im = document.createElement("img"); im.alt = ""; im.src = u; im.onclick = () => viewPhoto(u); th.appendChild(im);
        } catch (e) { /* skipped */ }
      }
      for (const v of it.voice || []) {
        if (!box || box !== d) return;
        try {
          const u = blobUrl(await mediaBytes(v.sha), v.mime || "audio/mp4");
          const w = document.createElement("div"); w.className = "vn";
          w.innerHTML = "<audio controls preload='none'></audio>" + (v.text ? "<span class='q'>" + esc(v.text) + "</span>" : "");
          w.querySelector("audio").src = u; th.after(w);
        } catch (e) { /* skipped */ }
      }
    }
  }

  function addMedia(it, filter) {
    const d = dialog("<div class='hd'><b>" + esc(it.id) + "</b> " + esc(it.description) + "<div class='sub'>Add photos or a voice note</div></div>" +
      "<div class='bd'>" + MEDIA_HTML + "</div><div class='ft'><span class='msg'></span><button type='button' data-a='cancel'>Cancel</button>" +
      "<button type='button' class='main' data-a='add'>Add</button></div>");
    const say = msgOf(d), media = mediaPicker(d, say);
    d.querySelector("[data-a=cancel]").onclick = () => { if (!busy) list(filter); };
    d.querySelector("[data-a=add]").onclick = async () => {
      stopRec();
      const m = media.files();
      if (!m.photos.length && !m.voice.length) { say("Add a photo or a voice note first.", true); return; }
      busy = true; lockAll(d, true);
      try { await call("punch_add_media", { out: NEXT, pid: it.id, photos: m.photos, voice: m.voice }, say, m.files); await reload(); busy = false; list(filter); }
      catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
    };
  }

  // ---- a sub's packet ---------------------------------------------------------------
  async function packet() {
    const d = dialog("<div class='hd'><b>Sub Packet</b><div class='sub'>One file with a sub's open items - where each is on the plan, " +
      "its photos and voice notes. They open it in any web browser, no account, tick what's done and send back a reply file; " +
      "Import Reply reads it in.</div></div><div class='bd'><label for='qsFdSub'>Sub</label><select id='qsFdSub'></select>" +
      "<div class='two'><div><label for='qsFdGc'>From (your company)</label><input id='qsFdGc'></div>" +
      "<div><label for='qsFdEm'>Replies to (email)</label><input id='qsFdEm' type='email' placeholder='pm@example.com'></div></div>" +
      "<label for='qsFdPj'>Project</label><input id='qsFdPj'>" +
      "<label for='qsFdLang'>Packet language</label><select id='qsFdLang'><option value='en'>English</option><option value='es'>Español</option><option value='fr'>Français</option></select></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='cancel'>Back</button>" +
      "<button type='button' class='main' data-a='make'>Make Packet</button></div>");
    const say = msgOf(d);
    d.querySelector("[data-a=cancel]").onclick = () => list();
    try {
      d.querySelector("#qsFdGc").value = localStorage.getItem("qsPunchGc") || "";
      d.querySelector("#qsFdEm").value = localStorage.getItem("qsPunchEmail") || "";
      // the sub's language: last one picked, else the screens' own (web-lang.js)
      d.querySelector("#qsFdLang").value = localStorage.getItem("qsPunchLang") ||
        (window.QSLang && ["es", "fr"].includes(window.QSLang.lang()) ? window.QSLang.lang() : "en");
    } catch (e) { /* none */ }
    const got = await call("punch_list", {}, say);
    const n = {};
    (got.items || []).forEach((it) => { if (it.assignee && ["open", "ready"].includes(it.status)) n[it.assignee] = (n[it.assignee] || 0) + 1; });
    const sel = d.querySelector("#qsFdSub");
    sel.innerHTML = Object.keys(n).sort().map((s) => "<option value='" + esc(s) + "'>" + esc(s) + " (" + n[s] + ")</option>").join("");
    if (!sel.options.length) { say("No open item has a sub in Assigned to yet.", true); d.querySelector("[data-a=make]").disabled = true; return; }
    d.querySelector("[data-a=make]").onclick = async () => {
      const sub = sel.value, gc = d.querySelector("#qsFdGc").value.trim(), em = d.querySelector("#qsFdEm").value.trim();
      const lang = ["es", "fr"].includes(d.querySelector("#qsFdLang").value) ? d.querySelector("#qsFdLang").value : "en";
      try { localStorage.setItem("qsPunchGc", gc); localStorage.setItem("qsPunchEmail", em); localStorage.setItem("qsPunchLang", lang); } catch (e) { /* none */ }
      busy = true; lockAll(d, true);
      try {
        const out = "/job/packet.html";
        const r = await call("punch_packet", { out, assignee: sub, gc, gc_email: em, project: d.querySelector("#qsFdPj").value.trim(), lang }, say);
        const html = await window.QSPy.readFile(out);
        // the job remembers the packet (so the reply is taken)
        const job = await window.QSPy.readFile(r.job);
        if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(job);
        const name = "Punch List - " + sub.replace(/[^A-Za-z0-9 ._-]+/g, "_") + ".html";
        const file = new File([html], name, { type: "text/html" });
        busy = false;
        if (navigator.canShare && navigator.canShare({ files: [file] })) {
          try { await navigator.share({ files: [file], title: "Punch list", text: "Your punch list items" }); say("Sent. Save PDF keeps the record of it."); lockAll(d, false); return; }
          catch (e) { if (e && e.name === "AbortError") { lockAll(d, false); return; } }
        }
        const a = document.createElement("a"); a.href = URL.createObjectURL(file); a.download = name; document.body.appendChild(a); a.click(); a.remove();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
        lockAll(d, false);
        say("Saved " + name + " (" + r.items + " item(s)). Email it to " + sub + ". Save PDF keeps the record of it.");
      } catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
    };
  }

  // ---- Daily Log (Dec 22) --------------------------------------------------------------
  // the day's weather, crews, work done, delays, deliveries, visitors,
  // equipment, safety and inspections, with photos and voice notes, kept
  // inside the PDF (app/fielddaily.py) - no server. The desktop opens the
  // same PDF (a Sync Folder carries it) and copies each day into Project
  // Center.
  const DAY_LINES = {
    manpower: { title: "Manpower", add: "Add crew", cols: [["company", "Company", "text", 3, "companies"], ["trade", "Trade", "text", 2, "trades"],
      ["workers", "Workers", "number", 1], ["hours", "Hours each", "number", 1], ["notes", "Work done", "text", 4]] },
    delays: { title: "Delays", add: "Add delay", cols: [["cause", "Cause", ["", "Weather", "Owner", "Design", "Sub", "Material", "Inspection", "Other"], 2],
      ["hours", "Hours lost", "number", 1], ["description", "Description", "text", 5]] },
    deliveries: { title: "Deliveries", add: "Add delivery", cols: [["time", "Time", "text", 1], ["supplier", "Supplier", "text", 2],
      ["contents", "Contents", "text", 4], ["received_by", "Received by", "text", 2]] },
    visitors: { title: "Visitors", add: "Add visitor", cols: [["name", "Name", "text", 2], ["company", "Company", "text", 2],
      ["purpose", "Purpose", "text", 4], ["time", "Time", "text", 1]] },
    equipment: { title: "Equipment", add: "Add equipment", cols: [["item", "Equipment", "text", 3, "equipment"], ["hours", "Hours", "number", 1],
      ["idle", "Idle hours", "number", 1], ["notes", "Notes", "text", 4]] },
  };
  const WX = [["sky", "Sky", "Cloudy"], ["high", "High °F", ""], ["low", "Low °F", ""], ["precip", "Rain in", ""], ["wind", "Wind mph", ""]];
  function today() { const t = new Date(); return new Date(t.getTime() - t.getTimezoneOffset() * 60000).toISOString().slice(0, 10); }

  function linesBox(d, key, rows, known) {
    const spec = DAY_LINES[key], wrap = d.querySelector(".ln[data-k='" + key + "']");
    const st = { rows: (rows || []).map((r) => Object.assign({}, r)) };
    const cell = (c, r, i) => {
      const [k, label, type, grow, list] = c, v = r[k] == null ? "" : r[k];
      const id = "qsDl_" + key + "_" + k + "_" + i;
      let input;
      if (Array.isArray(type)) input = "<select id='" + id + "' data-c='" + k + "'>" + type.map((o) => "<option" + (o === v ? " selected" : "") + ">" + esc(o) + "</option>").join("") + "</select>";
      else input = "<input id='" + id + "' data-c='" + k + "'" + (type === "number" ? " type='number' inputmode='decimal' min='0' step='any'" : "") +
        (list ? " list='qsDlList_" + list + "'" : "") + " value='" + esc(v) + "'>";
      return "<div style='flex:" + grow + " 1 " + (grow * 60) + "px'><label for='" + id + "'>" + label + "</label>" + input + "</div>";
    };
    const draw = () => {
      wrap.innerHTML = st.rows.map((r, i) => "<div class='lnrow' data-i='" + i + "'>" + spec.cols.map((c) => cell(c, r, i)).join("") +
        "<div class='lnx'><button type='button' data-x='" + i + "' aria-label='Remove'>✕</button></div></div>").join("");
      wrap.querySelectorAll("[data-c]").forEach((inp) => {
        inp.oninput = inp.onchange = () => { st.rows[+inp.closest(".lnrow").dataset.i][inp.dataset.c] = inp.value; };
      });
      wrap.querySelectorAll("button[data-x]").forEach((b) => { b.onclick = () => { st.rows.splice(+b.dataset.x, 1); draw(); }; });
    };
    st.add = (r) => { st.rows.push(r || {}); draw(); };
    st.set = (rows) => { st.rows = (rows || []).map((r) => Object.assign({}, r)); draw(); };
    d.querySelector("[data-add='" + key + "']").onclick = () => { st.add({}); const last = wrap.querySelector(".lnrow:last-child input,.lnrow:last-child select"); if (last) last.focus(); };
    draw();
    return st;
  }

  async function daily() {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    const d = dialog("<div class='hd'><b>Daily Log</b><div class='sub'>The job's daily logs, kept inside the PDF with their photos and voice notes " +
      "(the desktop copies them into Project Center)</div></div><div class='bd'><div class='items'><p class='msg'>Reading…</p></div></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='merge'>Merge Another Copy</button><button type='button' data-x='pdf'>PDF</button>" +
      "<button type='button' data-x='xlsx'>Excel</button><button type='button' data-a='close'>Close</button><button type='button' class='main' data-a='new'>New Day</button></div>");
    const say = msgOf(d);
    d.querySelector("[data-a=close]").onclick = close;
    d.querySelector("[data-a=merge]").onclick = () => merge();
    let got = { days: [], known: {} };
    d.querySelector("[data-a=new]").onclick = () => {
      const t = today(), have = got.days.find((x) => x.date === t);
      dayForm(have || null, got.known);
    };
    d.querySelectorAll("[data-x]").forEach((b) => {
      b.onclick = async () => {
        if (!got.days.length) { say("There are no daily logs yet. New Day starts today's.", true); return; }
        const kind = b.dataset.x, out = "/job/daily." + kind;
        busy = true; lockAll(d, true);
        try {
          const r = await call("daily_export", { out, kind }, say);
          const bytes = await window.QSPy.readFile(out);
          const type = kind === "pdf" ? "application/pdf" : "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
          const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([bytes], { type }));
          a.download = "Daily Log." + kind; document.body.appendChild(a); a.click(); a.remove();
          setTimeout(() => URL.revokeObjectURL(a.href), 4000);
          say("Saved Daily Log." + kind + " (" + r.days + " day(s)).");
        } catch (e) { say("That didn't work: " + (e && e.message), true); }
        busy = false; lockAll(d, false);
      };
    });
    const body = d.querySelector(".items");
    try { got = await call("daily_list", {}, (t) => { body.firstChild.textContent = t || "Reading…"; }); }
    catch (e) { body.innerHTML = "<p class='msg warn'>That didn't work: " + esc(e && e.message) + "</p>"; return; }
    if (!box || box !== d) return;
    const days = got.days || [];
    const men = days.reduce((n, x) => n + (x.man_hours || 0), 0);
    say(days.length ? days.length + " day(s) · " + Math.round(men) + " man-hours" : "");
    body.innerHTML = days.length ? days.map((x, i) =>
      "<div class='row'><div class='w'><b>" + esc(x.weekday + " " + x.date) + "</b> <span class='q'>" + esc(x.id) + "</span>" +
      "<div class='q'>" + esc([x.weather_text, x.workers ? x.workers + " workers, " + x.man_hours + " man-hours" : "",
        x.hours_lost ? x.hours_lost + " hours lost" : "", (x.photos || []).length ? x.photos.length + " photo(s)" : "",
        (x.voice || []).length ? x.voice.length + " voice note(s)" : "", x.status,
        x.copied && x.copied.no ? "in Project Center as " + x.copied.no : ""].filter(Boolean).join(" · ")) + "</div>" +
      (x.work ? "<div class='q'>" + esc(x.work.split("\n")[0].slice(0, 160)) + "</div>" : "") +
      "<div class='acts'><button type='button' data-o='" + i + "'>Open</button></div></div></div>").join("")
      : "<p>No daily logs here yet. New Day starts today's: crews, work done, delays, photos and voice notes.</p>";
    body.querySelectorAll("[data-o]").forEach((b) => { b.onclick = () => dayForm(days[+b.dataset.o], got.known); });
  }

  function dayForm(day, known) {
    known = known || {};
    const locked = !!(day && day.status === "Submitted");
    const sec = (key) => "<label>" + DAY_LINES[key].title + "</label><div class='ln' data-k='" + key + "'></div>" +
      "<button type='button' class='lnadd' data-add='" + key + "'>+ " + DAY_LINES[key].add + "</button>";
    const lists = ["companies", "trades", "equipment"].map((k) => "<datalist id='qsDlList_" + k + "'>" +
      (known[k] || []).map((v) => "<option value='" + esc(v) + "'>").join("") + "</datalist>").join("");
    const d = dialog("<div class='hd'><b>" + (day ? "Daily Log " + esc(day.weekday + " " + day.date) : "New Day") + "</b><div class='sub'>" +
      (day ? esc(day.id) + " · " + esc(day.status) + (locked ? " - reopen it to change it" : "") : "Today's daily log, saved inside the PDF") + "</div></div>" +
      "<div class='bd'>" + lists +
      "<div class='two'><div><label for='qsDlDate'>Date</label><input id='qsDlDate' type='date'></div>" +
      "<div><label for='qsDlBy'>Author</label><input id='qsDlBy'></div></div>" +
      "<label>Weather</label><div class='two wx'>" + WX.map(([k, t, ph]) => "<div><label for='qsDlW_" + k + "' class='sm'>" + t + "</label><input id='qsDlW_" + k + "' placeholder='" + ph + "'" +
        (k === "sky" ? "" : " inputmode='decimal'") + "></div>").join("") + "</div>" +
      "<label for='qsDlNotes'>Field notes</label><textarea id='qsDlNotes' placeholder='One per line: Acme Drywall 6 guys hanging L2 / Rain stopped work 2 hrs / Delivered rebar from Nucor 9am / City inspector passed footing'></textarea>" +
      "<div class='two' style='flex-wrap:wrap'><button type='button' data-a='draft'>Draft from Notes</button><button type='button' data-a='crew'>Same crew as last time</button>" +
      (window.QSAI ? "<button type='button' data-a='ai'>Clean Up with AI</button>" : "") + "</div><div class='aiwrap'></div>" +
      sec("manpower") +
      "<label for='qsDlWork'>Work performed</label><textarea id='qsDlWork'></textarea>" +
      sec("delays") + sec("deliveries") + sec("visitors") + sec("equipment") +
      "<label for='qsDlSafe'>Safety and incidents</label><textarea id='qsDlSafe'></textarea>" +
      "<label for='qsDlInsp'>Inspections today</label><textarea id='qsDlInsp'></textarea>" +
      "<label>Photos and voice notes on this day</label><div class='thumbs have'></div><div class='havevn'></div>" +
      MEDIA_HTML.replace("<label>Photos and voice notes</label>", "<label>Add photos and voice notes</label>") + "</div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='back'>Back</button>" +
      (day && !locked ? "<button type='button' data-a='del'>Delete</button>" : "") +
      (locked ? "<button type='button' class='blue' data-a='reopen'>Reopen</button>" :
        "<button type='button' data-a='submit'>Save and Submit</button><button type='button' class='main' data-a='save'>Save Draft</button>") + "</div>", true);
    const say = msgOf(d), q = (s) => d.querySelector(s);
    const media = mediaPicker(d, say);
    const boxes = {};
    Object.keys(DAY_LINES).forEach((k) => { boxes[k] = linesBox(d, k, day ? day[k] : [], known); });
    q("#qsDlDate").value = day ? day.date : today();
    q("#qsDlBy").value = day ? day.author || "" : "";
    WX.forEach(([k]) => { q("#qsDlW_" + k).value = day && day.weather ? day.weather[k] || "" : ""; });
    q("#qsDlNotes").value = day ? day.notes || "" : "";
    q("#qsDlWork").value = day ? day.work || "" : "";
    q("#qsDlSafe").value = day ? day.safety || "" : "";
    q("#qsDlInsp").value = day ? day.inspections_note || "" : "";
    const fields = () => {
      const f = { date: q("#qsDlDate").value, author: q("#qsDlBy").value.trim(), notes: q("#qsDlNotes").value,
        work: q("#qsDlWork").value, safety: q("#qsDlSafe").value, inspections_note: q("#qsDlInsp").value, weather: {} };
      WX.forEach(([k]) => { f.weather[k] = q("#qsDlW_" + k).value.trim(); });
      Object.keys(boxes).forEach((k) => { f[k] = boxes[k].rows; });
      return f;
    };
    if (locked) lockAll(d.querySelector(".bd"), true);
    q("[data-a=back]").onclick = () => { if (!busy) { stopRec(); daily(); } };
    if (!locked) {
      q("[data-a=draft]").onclick = async () => {
        const notes = q("#qsDlNotes").value.trim();
        if (!notes) { say("Type the day's notes first, one per line.", true); return; }
        try {
          const cur = fields();
          const r = await call("daily_draft", { notes, date: cur.date }, say);
          const g = r.fields || {};
          // added to what the form says now: crews already there aren't counted twice
          Object.keys(boxes).forEach((k) => {
            const have = boxes[k].rows;
            (g[k] || []).forEach((row) => {
              if (k === "manpower") {
                const same = have.find((m) => String(m.company || "").toLowerCase() === String(row.company || "").toLowerCase());
                if (same) { if (!same.notes) same.notes = row.notes || ""; return; }
              }
              // a line already there (drafted before) isn't added twice
              const key = (r) => DAY_LINES[k].cols.map((c) => String(r[c[0]] == null ? "" : r[c[0]]).trim().toLowerCase()).join("|");
              if (have.some((x) => key(x) === key(row))) return;
              have.push(row);
            });
            boxes[k].set(have);
          });
          [["work", "#qsDlWork"], ["safety", "#qsDlSafe"], ["inspections_note", "#qsDlInsp"]].forEach(([k, s]) => {
            const t = (g[k] || "").trim(), el = q(s);
            if (t && !el.value.includes(t)) el.value = el.value.trim() ? el.value.trim() + "\n" + t : t;
          });
          say("Sorted into crews, work, delays, deliveries, visitors, safety and inspections. Check it, then Save.");
        } catch (e) { say("That didn't work: " + (e && e.message), true); }
      };
      // Clean Up with AI (Dec 22, web-ai.js): work, safety and inspections
      // reworded as clear log entries by the person's own Cloud AI; shown
      // first, and used only when they tap Use This
      if (q("[data-a=ai]")) q("[data-a=ai]").onclick = async (e) => {
        if (busy) return;
        busy = true; e.target.disabled = true;
        try {
          const r = await window.QSAI.run((n, a) => call(n, a), "ai_daily_prompt", "ai_daily_check", { fields: fields() }, say);
          if (r) offer(q(".aiwrap"), [["Work performed", r.fields.work, "#qsDlWork"], ["Safety and incidents", r.fields.safety, "#qsDlSafe"],
            ["Inspections today", r.fields.inspections_note, "#qsDlInsp"]].filter((x) => x[1]), d, say);
        } catch (err) { say("That didn't work: " + (err && err.message), true); }
        busy = false; e.target.disabled = false;
      };
      q("[data-a=crew]").onclick = async () => {
        try {
          const r = await call("daily_last_crew", { before: q("#qsDlDate").value }, say);
          if (!(r.manpower || []).length) { say("No earlier day has crews on it yet.", true); return; }
          const have = boxes.manpower.rows;
          r.manpower.forEach((m) => { if (!have.some((x) => String(x.company || "").toLowerCase() === String(m.company || "").toLowerCase())) have.push(m); });
          boxes.manpower.set(have);
          say("Crews from the last day added. Change the counts if they're different today.");
        } catch (e) { say("That didn't work: " + (e && e.message), true); }
      };
    }
    // the day's own photos and voice notes, read out of the PDF
    (async () => {
      if (!day) return;
      const th = q(".thumbs.have"), vn = q(".havevn");
      const rm = (sha) => async () => {
        if (busy || locked) return;
        busy = true; lockAll(d, true);
        try { const r = await call("daily_remove_media", { out: NEXT, did: day.id, sha }, say); await reload(); busy = false; dayForm(r, known); }
        catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
      };
      for (const p of day.photos || []) {
        if (!box || box !== d) return;
        try {
          const u = blobUrl(await mediaBytes(p.sha), p.mime || "image/jpeg");
          const w = document.createElement("div"); w.className = "ph";
          w.innerHTML = "<img alt=''>" + (locked ? "" : "<button type='button' aria-label='Remove'>✕</button>");
          w.querySelector("img").src = u; w.querySelector("img").onclick = () => viewPhoto(u);
          if (!locked) w.querySelector("button").onclick = rm(p.sha);
          th.appendChild(w);
        } catch (e) { /* skipped */ }
      }
      for (const v of day.voice || []) {
        if (!box || box !== d) return;
        try {
          const u = blobUrl(await mediaBytes(v.sha), v.mime || "audio/mp4");
          const w = document.createElement("div"); w.className = "vn";
          w.innerHTML = "<audio controls preload='none'></audio>" + (locked ? "" : "<button type='button'>Remove</button>");
          w.querySelector("audio").src = u;
          if (!locked) w.querySelector("button").onclick = rm(v.sha);
          vn.appendChild(w);
        } catch (e) { /* skipped */ }
      }
    })();
    const save = async (submit) => {
      if (busy) return;
      stopRec();
      const f = fields();
      if (!f.date) { say("Pick the day.", true); return; }
      busy = true; lockAll(d, true);
      try {
        const m = media.files();
        let r = await call("daily_save", { out: NEXT, did: day ? day.id : null, fields: f, photos: m.photos, voice: m.voice }, say, m.files);
        if (submit) { await reload(); r = await call("daily_status", { out: NEXT, did: r.id, status: "Submitted" }, say); }
        await reload();
        busy = false;
        await daily();
        note(r.id + " (" + r.date + ") " + (submit ? "submitted" : "saved") + ". Save PDF keeps it.");
      } catch (e) {
        console.error("daily log:", e, e && e.trace);
        busy = false; lockAll(d, false);
        say("That didn't work: " + (e && e.message), true);
      }
    };
    if (locked) {
      q("[data-a=reopen]").disabled = false; q("[data-a=back]").disabled = false;
      q("[data-a=reopen]").onclick = async () => {
        busy = true;
        try { const r = await call("daily_status", { out: NEXT, did: day.id, status: "Draft" }, say); await reload(); busy = false; dayForm(r, known); }
        catch (e) { busy = false; say("That didn't work: " + (e && e.message), true); }
      };
    } else {
      q("[data-a=save]").onclick = () => save(false);
      q("[data-a=submit]").onclick = () => save(true);
      const del = q("[data-a=del]");
      if (del) {
        del.onclick = async () => {
          if (del.dataset.sure !== "1") { del.dataset.sure = "1"; del.textContent = "Delete " + day.id + "?"; say("Tap again to delete this day, its photos and voice notes."); return; }
          busy = true; lockAll(d, true);
          try { await call("daily_remove", { out: NEXT, did: day.id }, say); await reload(); busy = false; daily(); }
          catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
        };
      }
    }
  }

  // ---- Merge Another Copy (Dec 22) ---------------------------------------------------
  // the punch items, daily logs, photos and voice notes of another copy of
  // this job PDF (the office's, or a "conflicted copy" from a Sync Folder)
  // brought into the open one, item by item, nothing overwritten
  // (app/fieldmerge.py)
  function merge() {
    if (!app() || !app().pdfDocument) return note("Open the job's PDF first, then pick the other copy.");
    const d = dialog("<div class='hd'><b>Merge Another Copy</b><div class='sub'>Two copies of this job PDF both changed (the phone's and the " +
      "office's, or a conflicted copy in a Sync Folder)? Pick the other one: its punch items, daily logs, photos and voice notes come into " +
      "this one, item by item. Nothing here is overwritten.</div></div><div class='bd'><div class='res'></div></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='close'>Close</button>" +
      "<button type='button' class='main' data-a='pick'>Pick the Other Copy</button></div><input type='file' class='oth' accept='application/pdf,.pdf' hidden>");
    const say = msgOf(d), inp = d.querySelector(".oth"), res = d.querySelector(".res");
    d.querySelector("[data-a=close]").onclick = () => { if (!busy) close(); };
    d.querySelector("[data-a=pick]").onclick = () => inp.click();
    inp.onchange = async () => {
      const f = inp.files[0]; inp.value = "";
      if (!f) return;
      busy = true; lockAll(d, true);
      try {
        const got = await call("field_merge", { out: NEXT, other: "/job/other.pdf" }, say, { "/job/other.pdf": new Uint8Array(await f.arrayBuffer()) });
        await reload();
        const li = (t, xs) => xs && xs.length ? "<p><b>" + t + ":</b> " + xs.map(esc).join(", ") + "</p>" : "";
        res.innerHTML = "<p>" + esc(got.summary) + "</p>" + li("Punch items added", got.punch.added) + li("Punch items brought up to date", got.punch.updated) +
          li("Daily logs added", got.daily.added) + li("Daily logs joined", got.daily.merged) +
          "<p class='q'>Where the two copies wrote a day differently, both are kept (marked From the other copy). Tap Save PDF to keep the merged copy.</p>";
        say("Merged from " + (f.name || "the other copy") + ".");
      } catch (e) { say("That didn't work: " + (e && e.message), true); }
      busy = false; lockAll(d, false);
    };
  }

  // ---- Site Walk: 360 photos -------------------------------------------------------------
  function pano(pno, pt) {
    const inp = document.createElement("input");
    inp.type = "file"; inp.accept = "image/*";
    inp.onchange = async () => {
      const f = inp.files[0]; if (!f) return;
      const d = dialog("<div class='hd'><b>Add 360 Photo Here</b><div class='sub'>Page " + (pno + 1) + " - " + esc(f.name || "photo") +
        ". On an earlier 360 pin, it is the next walk of that spot.</div></div><div class='bd'>" +
        "<label for='qsFdCap'>Where is this? (optional)</label><input id='qsFdCap' placeholder='Level 2 corridor at grid C-4'>" +
        "<label for='qsFdWk'>Walk date</label><input id='qsFdWk' type='date'></div>" +
        "<div class='ft'><span class='msg'></span><button type='button' data-a='cancel'>Cancel</button><button type='button' class='blue' data-a='add'>Add</button></div>");
      const say = msgOf(d);
      d.querySelector("#qsFdWk").value = new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10);
      d.querySelector("[data-a=cancel]").onclick = () => { if (!busy) close(); };
      d.querySelector("[data-a=add]").onclick = async () => {
        busy = true; lockAll(d, true);
        try {
          // a 360 camera's own file keeps its 360 tag; a very big one is
          // made smaller here first
          const bytes = f.size <= PANO_KEEP ? new Uint8Array(await f.arrayBuffer()) : await shrink(f, PANO_SIDE, 0.88);
          const got = await call("walk_add", { out: NEXT, page: pno, x: pt[0], y: pt[1], file: "/job/pano.jpg", name: f.name || "",
            caption: d.querySelector("#qsFdCap").value.trim(), walk: d.querySelector("#qsFdWk").value }, say, { "/job/pano.jpg": bytes });
          await reload(pno);
          busy = false; close();
          note((got.is360 ? "360 photo " : "Photo ") + got.id + (got.spot !== got.id ? " added to spot " + got.spot : " pinned") + ". Save PDF keeps it.");
        } catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
      };
    };
    inp.click();
  }

  // the 360 view: the equirectangular photo looked at through a camera,
  // drawn by WebGL (a plain picture where WebGL isn't there)
  function PanoCanvas(cv) {
    const gl = cv.getContext("webgl", { preserveDrawingBuffer: true }) || cv.getContext("experimental-webgl");
    const st = { yaw: 0, pitch: 0, fov: 90, img: null, is360: false, gl, onview: null };
    let prog = null, tex = null;
    if (gl) {
      const vs = "attribute vec2 p;varying vec2 v;void main(){v=p;gl_Position=vec4(p,0.,1.);}";
      const fs = "precision highp float;varying vec2 v;uniform sampler2D t;uniform float yaw,pitch,tf,asp;" +
        "void main(){vec3 d=normalize(vec3(v.x*tf*asp,v.y*tf,1.));" +
        "float cp=cos(pitch),sp=sin(pitch);d=vec3(d.x,d.y*cp+d.z*sp,-d.y*sp+d.z*cp);" +
        "float cy=cos(yaw),sy=sin(yaw);d=vec3(d.x*cy+d.z*sy,d.y,-d.x*sy+d.z*cy);" +
        "float lon=atan(d.x,d.z),lat=asin(clamp(d.y,-1.,1.));" +
        "gl_FragColor=texture2D(t,vec2(lon/6.2831853+.5,.5-lat/3.1415927));}";
      const sh = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
      prog = gl.createProgram();
      gl.attachShader(prog, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(prog, sh(gl.FRAGMENT_SHADER, fs));
      gl.linkProgram(prog);
      const buf = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buf);
      gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    }
    const ctx2 = gl ? null : cv.getContext("2d");
    function size() {
      const r = cv.getBoundingClientRect(), k = Math.min(2, window.devicePixelRatio || 1);
      const w = Math.max(1, Math.round(r.width * k)), h = Math.max(1, Math.round(r.height * k));
      if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; }
    }
    function draw() {
      size();
      if (!st.img) return;
      if (gl && st.is360 && tex) {
        gl.viewport(0, 0, cv.width, cv.height);
        gl.useProgram(prog);
        const loc = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
        gl.uniform1f(gl.getUniformLocation(prog, "yaw"), st.yaw * Math.PI / 180);
        gl.uniform1f(gl.getUniformLocation(prog, "pitch"), st.pitch * Math.PI / 180);
        gl.uniform1f(gl.getUniformLocation(prog, "tf"), Math.tan(st.fov * Math.PI / 360));
        gl.uniform1f(gl.getUniformLocation(prog, "asp"), cv.width / cv.height);
        gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
        return;
      }
      // a plain photo (or no WebGL): the picture, whole
      const c = ctx2 || null;
      if (gl && !c) {               // WebGL canvas showing a plain photo
        if (!tex) return;
        gl.viewport(0, 0, cv.width, cv.height); gl.clearColor(0.09, 0.1, 0.11, 1); gl.clear(gl.COLOR_BUFFER_BIT);
        return;
      }
      c.fillStyle = "#18191c"; c.fillRect(0, 0, cv.width, cv.height);
      const k = Math.min(cv.width / st.img.width, cv.height / st.img.height);
      c.drawImage(st.img, (cv.width - st.img.width * k) / 2, (cv.height - st.img.height * k) / 2, st.img.width * k, st.img.height * k);
    }
    st.set = (img, is360) => {
      st.img = img; st.is360 = !!is360 && !!gl;
      if (gl && img) {
        // WebGL 1 limits: the texture at most the device's size
        let src = img;
        const max = Math.min(gl.getParameter(gl.MAX_TEXTURE_SIZE) || 4096, 8192);
        if (img.width > max) { const c = document.createElement("canvas"); c.width = max; c.height = Math.round(img.height * max / img.width); c.getContext("2d").drawImage(img, 0, 0, c.width, c.height); src = c; }
        tex = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, tex);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, src);
      }
      if (gl && img && !st.is360) {
        // a plain photo on a WebGL canvas: show it as an <img> instead
        cv.style.display = "none";
        let im = cv.parentNode.querySelector("img.flat[data-for='" + cv.id + "']");
        if (!im) { im = document.createElement("img"); im.className = "flat"; im.dataset.for = cv.id; im.style.cssText = "flex:1;min-width:0;object-fit:contain;background:#18191c;border-radius:8px;max-height:100%"; cv.after(im); }
        im.src = img.src; im.style.display = "";
      } else {
        cv.style.display = "";
        const im = cv.parentNode && cv.parentNode.querySelector("img.flat[data-for='" + cv.id + "']"); if (im) im.style.display = "none";
      }
      draw();
    };
    st.view = (y, p, f, quiet) => {
      st.yaw = ((y % 360) + 360) % 360; st.pitch = Math.max(-85, Math.min(85, p)); st.fov = Math.max(30, Math.min(115, f));
      draw(); if (!quiet && st.onview) st.onview(st.yaw, st.pitch, st.fov);
    };
    // drag to look around, the wheel or a pinch to zoom
    const pts = new Map(); let start = null;
    cv.addEventListener("pointerdown", (e) => {
      cv.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]);
      start = { yaw: st.yaw, pitch: st.pitch, fov: st.fov, x: e.clientX, y: e.clientY, dist: null };
      if (pts.size === 2) { const [a, b] = [...pts.values()]; start.dist = Math.hypot(a[0] - b[0], a[1] - b[1]); }
    });
    cv.addEventListener("pointermove", (e) => {
      if (!start || !pts.has(e.pointerId)) return;
      pts.set(e.pointerId, [e.clientX, e.clientY]);
      if (pts.size === 2 && start.dist) {
        const [a, b] = [...pts.values()]; const dd = Math.hypot(a[0] - b[0], a[1] - b[1]);
        st.view(st.yaw, st.pitch, start.fov * start.dist / Math.max(1, dd)); return;
      }
      const per = st.fov / Math.max(1, cv.getBoundingClientRect().width);
      st.view(start.yaw - (e.clientX - start.x) * per, start.pitch + (e.clientY - start.y) * per, st.fov);
    });
    const end = (e) => { pts.delete(e.pointerId); if (!pts.size) start = null; };
    cv.addEventListener("pointerup", end); cv.addEventListener("pointercancel", end);
    cv.addEventListener("wheel", (e) => { e.preventDefault(); st.view(st.yaw, st.pitch, st.fov + (e.deltaY > 0 ? 6 : -6)); }, { passive: false });
    st.draw = draw;
    return st;
  }

  function loadImage(bytes, mime) {
    return new Promise((ok, bad) => {
      const im = new Image(); im.onload = () => ok(im); im.onerror = () => bad(new Error("That photo couldn't be shown."));
      im.src = blobUrl(bytes, mime || "image/jpeg");
    });
  }

  async function walk(spotId) {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    const d = dialog("<div class='hd'><b>Site Walk (360 Photos)</b><div class='sub'>Each spot keeps every walk. Drag to look around, " +
      "pinch or the wheel to zoom; Side by side shows an earlier walk turned the same way.</div></div>" +
      "<div class='bd'><div class='walk'><div class='list'><p class='msg'>Reading…</p></div><div class='vw'>" +
      "<div class='bar'><select class='w1' aria-label='Walk'></select><label style='margin:0;display:flex;gap:6px;align-items:center'>" +
      "<input type='checkbox' class='cmp'> Side by side with</label><select class='w2' aria-label='Earlier walk'></select></div>" +
      "<div class='cv'><canvas id='qsPanoA'></canvas><canvas id='qsPanoB' style='display:none'></canvas></div>" +
      "<div class='q info' style='color:#5f6470;font-size:13px;margin-top:4px'></div></div></div></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='go'>Show on Plan</button>" +
      "<button type='button' data-a='report'>Report (PDF)</button><button type='button' data-a='new'>360 Photo Here</button>" +
      "<button type='button' data-a='close'>Close</button></div>", true);
    const say = msgOf(d);
    d.querySelector("[data-a=close]").onclick = close;
    d.querySelector("[data-a=new]").onclick = () => { close(); startPlacing("pano"); };
    const A = PanoCanvas(d.querySelector("#qsPanoA")), B = PanoCanvas(d.querySelector("#qsPanoB"));
    A.onview = (y, p, f) => B.view(y, p, f, true); B.onview = (y, p, f) => A.view(y, p, f, true);
    let got;
    try { got = await call("walk_list", {}, say); } catch (e) { say("That didn't work: " + (e && e.message), true); return; }
    if (!box || box !== d) return;
    const spots = got.spots || [];
    const lst = d.querySelector(".list");
    if (!spots.length) { lst.innerHTML = "<p>No 360 photos yet. Tap 360 Photo Here, then the spot on the plan where it was taken.</p>"; return; }
    lst.innerHTML = spots.map((sp, i) => {
      const cap = (sp.shots.slice().reverse().find((s) => s.caption) || {}).caption || "";
      return "<div class='sp' data-i='" + i + "'><b>" + esc(sp.spot) + "</b> " + esc(sp.sheet || "page " + (sp.page + 1)) +
        (cap ? "<div class='q'>" + esc(cap) + "</div>" : "") + "<div class='q'>" + sp.shots.length + " walk(s), last " + esc(sp.shots[sp.shots.length - 1].day) + "</div></div>";
    }).join("");
    const cache = {};
    async function show(canvas, shot) {
      if (!shot) return;
      if (!cache[shot.sha]) cache[shot.sha] = loadImage(await mediaBytes(shot.sha), "image/jpeg");
      canvas.set(await cache[shot.sha], shot.is360);
    }
    let cur = null;
    async function pickSpot(i) {
      cur = spots[i];
      lst.querySelectorAll(".sp").forEach((el) => el.classList.toggle("on", +el.dataset.i === i));
      const opts = cur.shots.slice().reverse().map((s) => "<option value='" + esc(s.id) + "'>" + esc(s.day + (s.is360 ? "" : " (photo)")) + "</option>").join("");
      d.querySelector(".w1").innerHTML = opts; d.querySelector(".w2").innerHTML = opts;
      if (cur.shots.length > 1) d.querySelector(".w2").selectedIndex = 1;
      d.querySelector(".cmp").disabled = cur.shots.length < 2;
      if (cur.shots.length < 2) d.querySelector(".cmp").checked = false;
      await render();
    }
    async function render() {
      if (!cur) return;
      const s1 = cur.shots.find((s) => s.id === d.querySelector(".w1").value);
      const side = d.querySelector(".cmp").checked;
      d.querySelector("#qsPanoB").style.display = side ? "" : "none";
      const flatB = d.querySelector("img.flat[data-for='qsPanoB']"); if (flatB && !side) flatB.style.display = "none";
      say("Loading the photo…");
      try {
        await show(A, s1);
        if (side) { await show(B, cur.shots.find((s) => s.id === d.querySelector(".w2").value)); B.view(A.yaw, A.pitch, A.fov, true); }
        say("");
      } catch (e) { say("That didn't work: " + (e && e.message), true); }
      d.querySelector(".info").textContent = s1 ? [s1.id, s1.caption || "no caption", s1.is360 ? "360 photo" : "photo", s1.by ? "by " + s1.by : ""].filter(Boolean).join(" · ") : "";
    }
    d.querySelector(".w1").onchange = render; d.querySelector(".w2").onchange = render; d.querySelector(".cmp").onchange = render;
    lst.querySelectorAll(".sp").forEach((el) => { el.onclick = () => pickSpot(+el.dataset.i); });
    d.querySelector("[data-a=go]").onclick = () => { if (cur) { close(); app().page = cur.page + 1; } };
    d.querySelector("[data-a=report]").onclick = async () => {
      busy = true;
      try {
        const out = "/job/walk.pdf";
        await call("walk_report", { out }, say);
        const pdf = await window.QSPy.readFile(out);
        const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([pdf], { type: "application/pdf" }));
        a.download = "Site Walk.pdf"; document.body.appendChild(a); a.click(); a.remove();
        say("Saved Site Walk.pdf.");
      } catch (e) { say("That didn't work: " + (e && e.message), true); }
      busy = false;
    };
    window.addEventListener("resize", () => { A.draw(); B.draw(); });
    const at = Math.max(0, spots.findIndex((sp) => sp.spot === spotId));
    await pickSpot(at);
  }

  // ---- Three-phase inspections (Dec 22) ----------------------------------------------
  // preparatory, initial and follow-up inspections of a feature of work, the
  // desktop's Project > Three-Phase Inspections (app/qa.py), kept inside the
  // PDF: each check passed, failed or n/a with a note; closing it puts the
  // failed checks on the punch list; the next phase starts from it.
  async function inspections() {
    if (!app() || !app().pdfDocument) return note("Open a drawing first.");
    const d = dialog("<div class='hd'><b>Three-Phase Inspections</b><div class='sub'>Preparatory, initial and follow-up inspections, kept inside the PDF " +
      "(failed checks go on the punch list)</div></div><div class='bd'><div class='items'><p>Reading…</p></div></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='close'>Close</button><button type='button' class='main' data-a='new'>New Inspection</button></div>");
    const say = msgOf(d);
    d.querySelector("[data-a=close]").onclick = close;
    let got = null;
    d.querySelector("[data-a=new]").onclick = () => { if (got) inspNew(got); };
    const body = d.querySelector(".items");
    try { got = await call("insp_list", {}, (t) => { body.firstChild.textContent = t || "Reading…"; }); }
    catch (e) { body.innerHTML = "<p class='warn'>That didn't work: " + esc(e && e.message) + "</p>"; return; }
    if (!box || box !== d) return;
    const items = got.items || [];
    const open = items.filter((i) => i.status === "open").length;
    say(items.length ? items.length + " inspection(s) · " + open + " open" : "");
    body.innerHTML = items.length ? items.map((i, n) =>
      "<div class='row'><div class='w'><b>" + esc(i.phase_label + ": " + i.feature) + "</b> <span class='q'>" + esc(i.id) + "</span>" +
      "<div class='q'>" + esc([i.date, i.area, i.trade, i.answered + " of " + i.items.length + " checked",
        i.fails ? i.fails + " failed" : "", (i.punch || []).length ? "punch " + i.punch.join(", ") : ""].filter(Boolean).join(" · ")) +
      " · <span class='st-" + esc(i.status) + "'>" + esc(i.status === "open" ? "Open" : i.status === "passed" ? "Passed" : "Failed") + "</span></div>" +
      "<div class='acts'><button type='button' data-o='" + n + "'>Open</button></div></div></div>").join("")
      : "<p>No inspections here yet. New Inspection starts one: the preparatory meeting, the initial work, or the follow-up.</p>";
    body.querySelectorAll("[data-o]").forEach((b) => { b.onclick = () => inspForm(items[+b.dataset.o], got); });
  }

  function inspNew(got) {
    const phases = got.phases || [];
    const d = dialog("<div class='hd'><b>New Inspection</b><div class='sub'>One feature of work, such as Metal stud framing, Level 2</div></div><div class='bd'>" +
      "<div class='two'><div><label for='qsQiPhase'>Phase</label><select id='qsQiPhase'>" +
        phases.map(([k, t]) => "<option value='" + esc(k) + "'>" + esc(t) + "</option>").join("") + "</select></div>" +
      "<div><label for='qsQiDate'>Date</label><input id='qsQiDate' type='date'></div></div>" +
      "<label for='qsQiFeat'>Feature of work</label><input id='qsQiFeat' placeholder='Metal stud framing, Level 2'>" +
      "<div class='two'><div><label for='qsQiArea'>Area</label><input id='qsQiArea'></div><div><label for='qsQiTrade'>Trade</label><input id='qsQiTrade'></div></div>" +
      "<div class='two'><div><label for='qsQiSpec'>Spec section</label><input id='qsQiSpec' placeholder='09 22 16'></div>" +
      "<div><label for='qsQiBy'>Inspector</label><input id='qsQiBy'></div></div>" +
      "<label for='qsQiWho'>Attendees</label><input id='qsQiWho'>" +
      "<label for='qsQiChecks'>Checklist (one check per line)</label><textarea id='qsQiChecks' rows='8'></textarea></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='back'>Back</button><button type='button' class='main' data-a='go'>Start Inspection</button></div>", true);
    const say = msgOf(d), q = (s) => d.querySelector(s);
    const tpl = got.templates || {};
    let touched = false;
    const fill = () => { if (!touched) q("#qsQiChecks").value = (tpl[q("#qsQiPhase").value] || []).join("\n"); };
    q("#qsQiChecks").oninput = () => { touched = true; };
    q("#qsQiPhase").onchange = fill;
    q("#qsQiDate").value = today();
    fill();
    q("[data-a=back]").onclick = () => { if (!busy) inspections(); };
    q("[data-a=go]").onclick = async () => {
      const feature = q("#qsQiFeat").value.trim();
      if (!feature) { say("Name the feature of work being inspected.", true); q("#qsQiFeat").focus(); return; }
      const checks = q("#qsQiChecks").value.split("\n").map((x) => x.trim()).filter(Boolean);
      if (!checks.length) { say("The checklist is empty.", true); return; }
      busy = true; lockAll(d, true);
      try {
        const r = await call("insp_new", { out: NEXT, phase: q("#qsQiPhase").value, feature, area: q("#qsQiArea").value.trim(),
          trade: q("#qsQiTrade").value.trim(), spec: q("#qsQiSpec").value.trim(), attendees: q("#qsQiWho").value.trim(),
          inspector: q("#qsQiBy").value.trim(), date: q("#qsQiDate").value, checks }, say);
        await reload();
        busy = false;
        inspForm(r, got);
        note(r.id + " started. Save PDF keeps it.");
      } catch (e) { busy = false; lockAll(d, false); say("That didn't work: " + (e && e.message), true); }
    };
  }

  function inspForm(i, got) {
    const open = i.status === "open";
    const last = (got.phases || []).length && i.phase === got.phases[got.phases.length - 1][0];
    const R = [["pass", "Pass"], ["fail", "Fail"], ["n/a", "N/A"]];
    const d = dialog("<div class='hd'><b>" + esc(i.phase_label + " inspection: " + i.feature) + "</b><div class='sub'>" +
      esc([i.id, i.date, i.area, i.trade, i.spec, i.inspector].filter(Boolean).join(" · ")) + " · <span class='st-" + esc(i.status) + "'>" +
      esc(open ? "Open" : i.status === "passed" ? "Passed" : "Failed") + "</span></div></div><div class='bd'>" +
      i.items.map((x, n) => "<div class='ck' data-n='" + n + "'><div class='t'>" + (n + 1) + ". " + esc(x.check) + "</div>" +
        "<div class='chips'>" + R.map(([k, t]) => "<button type='button' class='" + (k === "n/a" ? "na" : k) + (x.result === k ? " on" : "") +
          "' data-r='" + k + "' aria-pressed='" + (x.result === k) + "'>" + t + "</button>").join("") + "</div>" +
        "<input data-note placeholder='Note (what failed, where)' aria-label='Note for check " + (n + 1) + "' value='" + esc(x.note || "") + "'></div>").join("") +
      "<label for='qsQiNotes'>Notes</label><textarea id='qsQiNotes'></textarea>" +
      (open ? "<label for='qsQiDue'>Fix failed checks by (punch item due date)</label><input id='qsQiDue' type='date'>" : "") +
      ((i.punch || []).length ? "<p class='q'>Added to the punch list: " + esc(i.punch.join(", ")) + "</p>" : "") + "</div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='back'>Back</button><button type='button' data-a='pdf'>PDF</button>" +
      (open ? "<button type='button' data-a='save'>Save</button><button type='button' class='main' data-a='done'>Close Inspection</button>"
        : (last ? "" : "<button type='button' class='main' data-a='next'>Start Next Phase</button>")) + "</div>", true);
    const say = msgOf(d), q = (s) => d.querySelector(s);
    const ans = i.items.map((x) => ({ result: x.result || "", note: x.note || "" }));
    q("#qsQiNotes").value = i.notes || "";
    d.querySelectorAll(".ck").forEach((c) => {
      const n = +c.dataset.n;
      c.querySelectorAll("[data-r]").forEach((b) => {
        b.onclick = () => {
          ans[n].result = ans[n].result === b.dataset.r ? "" : b.dataset.r;
          c.querySelectorAll("[data-r]").forEach((o) => { const on = o.dataset.r === ans[n].result; o.classList.toggle("on", on); o.setAttribute("aria-pressed", on); });
          const left = ans.filter((a) => !a.result).length, fails = ans.filter((a) => a.result === "fail").length;
          say(left ? left + " check(s) left" + (fails ? " · " + fails + " failed" : "") : fails ? fails + " failed: closing puts them on the punch list" : "Every check passed or n/a");
        };
      });
      c.querySelector("[data-note]").oninput = (e) => { ans[n].note = e.target.value; };
    });
    if (!open) lockAll(d.querySelector(".bd"), true);
    q("[data-a=back]").onclick = () => { if (!busy) inspections(); };
    const run = async (fn) => {
      busy = true; lockAll(d, true);
      try { await fn(); } catch (e) { say("That didn't work: " + (e && e.message), true); }
      busy = false; if (box === d) { lockAll(d, false); if (!open) lockAll(d.querySelector(".bd"), true); }
    };
    q("[data-a=pdf]").onclick = () => run(async () => {
      if (open) { await call("insp_save", { out: NEXT, iid: i.id, answers: ans, notes: q("#qsQiNotes").value }, say); await reload(); }
      const out = "/job/inspection.pdf";
      await call("insp_pdf", { out, iid: i.id }, say);
      const bytes = await window.QSPy.readFile(out);
      const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
      a.download = "Inspection " + i.id + ".pdf"; document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      say("Saved Inspection " + i.id + ".pdf.");
    });
    if (open) {
      const save = (closeIt) => run(async () => {
        if (closeIt) {
          const left = ans.map((a, n) => a.result ? 0 : n + 1).filter(Boolean);
          if (left.length) { say("Mark every check first (still open: " + left.join(", ") + ").", true); return; }
        }
        let pg = null; try { pg = app().page - 1; } catch (e) { /* none */ }
        const r = await call("insp_save", { out: NEXT, iid: i.id, answers: ans, notes: q("#qsQiNotes").value, close: closeIt,
          due: q("#qsQiDue").value, page: pg }, say);
        await reload();
        busy = false;
        inspForm(r, got);
        note(closeIt ? r.id + " closed: " + (r.status === "passed" ? "passed" : r.fails + " failed, added to the punch list (" + r.punch.join(", ") + ")") + ". Save PDF keeps it."
          : r.id + " saved. Save PDF keeps it.");
      });
      q("[data-a=save]").onclick = () => save(false);
      q("[data-a=done]").onclick = () => save(true);
    } else if (q("[data-a=next]")) {
      q("[data-a=next]").onclick = () => run(async () => {
        const r = await call("insp_next", { out: NEXT, iid: i.id }, say);
        await reload();
        busy = false;
        inspForm(r, got);
        note(r.id + " (" + r.phase_label + ") started for " + r.feature + ". Save PDF keeps it.");
      });
    }
  }

  // ---- the Field chooser and buttons ------------------------------------------------
  let pick = null;
  function closePick() { if (pick) { pick.remove(); pick = null; } }
  function chooser(anchor) {
    closePick();
    pick = document.createElement("div");
    pick.id = "qsFieldPick";
    const rows = [["Punch Pin (New Punch Item Here)", () => startPlacing("punch")], ["Punch List", () => list()],
                  ["Daily Log", () => daily()], ["Inspections", () => inspections()], ["Sub Packet", () => packet()], ["Merge Another Copy", () => merge()], ["360 Photo Here", () => startPlacing("pano")], ["Site Walk (360 Photos)", () => walk()]];
    pick.innerHTML = rows.map((r, i) => "<button type='button' data-i='" + i + "'>" + r[0] + "</button>").join("");
    pick.querySelectorAll("button").forEach((b) => { b.onclick = () => { closePick(); rows[+b.dataset.i][1](); }; });
    const r = anchor && anchor.getBoundingClientRect ? anchor.getBoundingClientRect() : { left: innerWidth / 2 - 110, bottom: innerHeight / 2 - 120, top: 0 };
    document.body.appendChild(pick);
    const h = pick.offsetHeight;
    pick.style.left = Math.max(6, Math.min(r.left, innerWidth - 240)) + "px";
    pick.style.top = (r.bottom + h + 8 < innerHeight ? r.bottom + 4 : Math.max(6, (r.top || innerHeight) - h - 4)) + "px";
  }

  async function start() {
    try {
      const r = await fetch(new URL("../../version.json", document.baseURI).href, { cache: "no-store" });
      if (!r.ok || !(await r.json()).estimate) return;      // no engine in this build
    } catch (e) { return; }
    css();
    hook();
    // beside RFI Pin on a computer's wide top row
    let anchor = null;
    for (let i = 0; i < 60 && !anchor; i++) {
      anchor = document.getElementById("qsWebRfi") || (i > 30 && (document.getElementById("qsWebBidPrep") || document.getElementById("qsWebBid")));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (anchor && !document.getElementById("qsWebField")) {
      const b = anchor.cloneNode(false);
      b.id = "qsWebField"; b.textContent = "Field"; b.title = TIP;
      b.dataset.qsShort = "Field";
      b.addEventListener("click", (e) => { e.stopPropagation(); chooser(b); });
      anchor.after(b);
    }
    // the >> menu (the iPad; on a computer too)
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsPunchMenuBtn")) {
      const mk = (id, text, fn, title) => {
        const m = document.createElement("button");
        m.id = id; m.type = "button"; m.className = "toolbarButton labeled qsFieldMenu";
        m.innerHTML = "<span>" + text + "</span>"; m.title = title;
        m.addEventListener("click", () => {
          const a = app();
          if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
          fn();
        });
        return m;
      };
      const items = [mk("qsPunchMenuBtn", "Punch Pin (New Punch Item Here)", () => startPlacing("punch"), "A punch item with photos and voice notes, pinned on the plan"),
                     mk("qsPunchListBtn", "Punch List", () => list(), "The job's punch list; packets for subs"),
                     mk("qsDailyMenuBtn", "Daily Log", () => daily(), "The day's crews, work, delays, photos and voice notes, kept in the PDF"),
                     mk("qsInspMenuBtn", "Three-Phase Inspections", () => inspections(), "Preparatory, initial and follow-up inspections; failed checks go on the punch list"),
                     mk("qsWalkMenuBtn", "Site Walk (360 Photos)", () => walk(), "360 photos tied to spots on the plan")];
      const after = document.getElementById("qsRfiListBtn") || document.getElementById("qsRfiMenuBtn");
      if (after && sec.contains(after)) { let at = after; for (const m of items) { at.after(m); at = m; } }
      else items.reverse().forEach((m) => sec.insertBefore(m, sec.firstChild));
    }
  }

  window.QSField = { place: startPlacing, punchForm, list, packet, pano, walk, daily, dayForm, inspections, inspForm, merge, close, stop: stopPlacing, chooser };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 120), 0)).catch((e) => console.error("field:", e));
  });
})();
