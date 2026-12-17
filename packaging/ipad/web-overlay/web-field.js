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
//   two walks side by side. Save PDF keeps all of it. Nothing is uploaded.
(function () {
  "use strict";
  const JOB = "/job/job.pdf", NEXT = "/job/job-next.pdf";
  const PHOTO_SIDE = 2400, PANO_KEEP = 15 * 1024 * 1024, PANO_SIDE = 5376;
  let placing = null, banner = null, box = null, busy = false;
  const TIP = "Field: punch items with photos and voice notes pinned on the plan, " +
    "packets for subs, and 360 photos of the site";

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
      "#qsField .walk{display:flex;gap:12px;height:100%}#qsField .walk .list{width:240px;flex:none;overflow:auto}" +
      "#qsField .walk .list .sp{padding:8px;border-radius:8px;cursor:pointer}#qsField .walk .list .sp.on{background:#e8efff}" +
      "#qsField .walk .vw{flex:1;display:flex;flex-direction:column;min-width:0}" +
      "#qsField .walk .cv{flex:1;display:flex;gap:6px;min-height:200px}" +
      "#qsField .walk canvas{flex:1;min-width:0;width:100%;height:100%;background:#18191c;border-radius:8px;touch-action:none;cursor:grab}" +
      "#qsField .walk .bar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin:6px 0}" +
      "#qsField .walk .bar select{width:auto;min-width:140px}" +
      "#qsFieldPick{position:fixed;z-index:199500;background:#fff;border:1px solid #d1d5db;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.2);padding:4px;min-width:200px}" +
      "#qsFieldPick button{display:block;width:100%;text-align:left;border:none;background:none;padding:9px 14px;font:14px system-ui,sans-serif;cursor:pointer;border-radius:6px;color:#16181d}" +
      "#qsFieldPick button:hover{background:#f1f3f5}" +
      "#qsFieldView{position:fixed;inset:0;z-index:201000;background:rgba(0,0,0,.9);display:flex;align-items:center;justify-content:center}" +
      "#qsFieldView img{max-width:96vw;max-height:92vh}" +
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
        "<div class='ph'><img alt='' src='" + p.url + "' data-i='" + i + "'><button type='button' data-x='" + i + "' aria-label='Remove'>✕</button></div>").join("");
      d.querySelector(".vns").innerHTML = st.voice.map((v, i) =>
        "<div class='vn'><audio controls src='" + v.url + "'></audio><button type='button' data-v='" + i + "'>Remove</button></div>").join("");
      d.querySelectorAll(".media img").forEach((im) => { im.onclick = () => viewPhoto(im.src); });
      d.querySelectorAll(".media button[data-x]").forEach((b) => { b.onclick = () => { st.photos.splice(+b.dataset.x, 1); draw(); }; });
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
  function punchForm(pno, pt) {
    const d = dialog(
      "<div class='hd'><b>New Punch Item Here</b><div class='sub'>Page " + (pno + 1) +
      " - a pin goes on the spot you picked, with the photos and voice notes</div></div>" +
      "<div class='bd'><label for='qsFdD'>What needs fixing</label><textarea id='qsFdD' placeholder='e.g. Cracked tile at the shower curb'></textarea>" +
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
      "<div><label for='qsFdEm'>Replies to (email)</label><input id='qsFdEm' type='email' placeholder='pm@yourcompany.com'></div></div>" +
      "<label for='qsFdPj'>Project</label><input id='qsFdPj'></div>" +
      "<div class='ft'><span class='msg'></span><button type='button' data-a='cancel'>Back</button>" +
      "<button type='button' class='main' data-a='make'>Make Packet</button></div>");
    const say = msgOf(d);
    d.querySelector("[data-a=cancel]").onclick = () => list();
    try {
      d.querySelector("#qsFdGc").value = localStorage.getItem("qsPunchGc") || "";
      d.querySelector("#qsFdEm").value = localStorage.getItem("qsPunchEmail") || "";
    } catch (e) { /* none */ }
    const got = await call("punch_list", {}, say);
    const n = {};
    (got.items || []).forEach((it) => { if (it.assignee && ["open", "ready"].includes(it.status)) n[it.assignee] = (n[it.assignee] || 0) + 1; });
    const sel = d.querySelector("#qsFdSub");
    sel.innerHTML = Object.keys(n).sort().map((s) => "<option value='" + esc(s) + "'>" + esc(s) + " (" + n[s] + ")</option>").join("");
    if (!sel.options.length) { say("No open item has a sub in Assigned to yet.", true); d.querySelector("[data-a=make]").disabled = true; return; }
    d.querySelector("[data-a=make]").onclick = async () => {
      const sub = sel.value, gc = d.querySelector("#qsFdGc").value.trim(), em = d.querySelector("#qsFdEm").value.trim();
      try { localStorage.setItem("qsPunchGc", gc); localStorage.setItem("qsPunchEmail", em); } catch (e) { /* none */ }
      busy = true; lockAll(d, true);
      try {
        const out = "/job/packet.html";
        const r = await call("punch_packet", { out, assignee: sub, gc, gc_email: em, project: d.querySelector("#qsFdPj").value.trim() }, say);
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

  // ---- the Field chooser and buttons ------------------------------------------------
  let pick = null;
  function closePick() { if (pick) { pick.remove(); pick = null; } }
  function chooser(anchor) {
    closePick();
    pick = document.createElement("div");
    pick.id = "qsFieldPick";
    const rows = [["Punch Pin (New Punch Item Here)", () => startPlacing("punch")], ["Punch List", () => list()],
                  ["Sub Packet", () => packet()], ["360 Photo Here", () => startPlacing("pano")], ["Site Walk (360 Photos)", () => walk()]];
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
                     mk("qsWalkMenuBtn", "Site Walk (360 Photos)", () => walk(), "360 photos tied to spots on the plan")];
      const after = document.getElementById("qsRfiListBtn") || document.getElementById("qsRfiMenuBtn");
      if (after && sec.contains(after)) { let at = after; for (const m of items) { at.after(m); at = m; } }
      else items.reverse().forEach((m) => sec.insertBefore(m, sec.firstChild));
    }
  }

  window.QSField = { place: startPlacing, punchForm, list, packet, pano, walk, close, stop: stopPlacing, chooser };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 120), 0)).catch((e) => console.error("field:", e));
  });
})();
