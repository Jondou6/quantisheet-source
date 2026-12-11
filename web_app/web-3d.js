// QuantiSheet on the web - 3D Check View (Dec 10). The page's takeoff
// stood up in 3D to turn and look over, as Takeoff > 3D Check View does
// on a computer. The shapes and the "worth a look" list come from the
// desktop's own code (app/view3d.py, run here by web-py.js); this file
// only turns and draws them, so the two versions cannot disagree. A
// picture for checking: nothing here changes a quantity, and nothing is
// uploaded.
(function () {
  "use strict";
  let box = null, scene = null, yaw = 35, pitch = 35, zoom = 1, mark = [], drag = null;

  // The faces turned and flattened, far ones first (view3d.project).
  function project(faces, yawDeg, pitchDeg) {
    if (!faces || !faces.length) return { flat: [], box: [0, 0, 1, 1] };
    let n = 0, cx = 0, cy = 0;
    for (const f of faces) for (const p of f.pts) { cx += p[0]; cy += p[1]; n++; }
    cx /= n; cy /= n;
    const ya = yawDeg * Math.PI / 180, pa = Math.max(5, Math.min(90, pitchDeg)) * Math.PI / 180;
    const cyw = Math.cos(ya), syw = Math.sin(ya), sp = Math.sin(pa), cp = Math.cos(pa);
    const flat = [];
    for (const f of faces) {
      const poly = [];
      let depth = 0;
      for (const p of f.pts) {
        const x = p[0] - cx, y = p[1] - cy, z = p[2];
        const rx = x * cyw - y * syw, ry = x * syw + y * cyw;
        poly.push([rx, ry * sp - z * cp]);
        depth += ry * cp + z * sp;
      }
      depth /= f.pts.length;
      let shade = 1;
      if (!f.top) {
        const a = f.pts[0], b = f.pts[1];
        const nx = b[1] - a[1], ny = -(b[0] - a[0]), ln = Math.hypot(nx, ny) || 1;
        shade = 0.55 + 0.3 * Math.abs((nx * cyw - ny * syw) * 0.6 + (nx * syw + ny * cyw) * 0.8) / ln;
      }
      flat.push({ poly, depth, shade, top: f.top, color: f.color, kind: f.kind, m: f.m, pending: f.pending });
    }
    flat.sort((a, b) => (a.depth - b.depth) || ((a.top ? 1 : 0) - (b.top ? 1 : 0)));
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
    for (const f of flat) for (const p of f.poly) {
      x0 = Math.min(x0, p[0]); y0 = Math.min(y0, p[1]); x1 = Math.max(x1, p[0]); y1 = Math.max(y1, p[1]);
    }
    return { flat, box: [x0, y0, x1, y1] };
  }

  function draw() {
    if (!box) return 0;
    const c = box.querySelector("canvas");
    const r = c.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    c.width = Math.max(1, Math.round(r.width * dpr));
    c.height = Math.max(1, Math.round(r.height * dpr));
    const g = c.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.fillStyle = "#f8f9fb";
    g.fillRect(0, 0, r.width, r.height);
    const got = project(scene ? scene.faces : [], yaw, pitch);
    c.dataset.drawn = String(got.flat.length);
    if (!got.flat.length) {
      g.fillStyle = "#666";
      g.font = "14px system-ui,sans-serif";
      g.textAlign = "center";
      g.fillText("No measurements on this page yet.", r.width / 2, r.height / 2);
      return 0;
    }
    const w = Math.max(got.box[2] - got.box[0], 1e-9), h = Math.max(got.box[3] - got.box[1], 1e-9);
    const k = Math.min((r.width - 30) / w, (r.height - 30) / h) * zoom;
    const ox = r.width / 2 - (got.box[0] + got.box[2]) / 2 * k, oy = r.height / 2 - (got.box[1] + got.box[3]) / 2 * k;
    for (const f of got.flat) {
      const hot = mark.includes(f.m);
      const col = hot ? [0.92, 0.15, 0.15] : f.color;
      const s = f.shade;
      const ch = (v) => Math.round(255 * Math.min(1, v * s + (1 - s) * 0.1));
      const alpha = f.kind === "wall" ? 0.6 : (f.kind === "slab" ? 0.8 : 0.92);
      g.fillStyle = "rgba(" + ch(col[0]) + "," + ch(col[1]) + "," + ch(col[2]) + "," + alpha + ")";
      g.strokeStyle = "rgba(40,40,50,.65)";
      g.lineWidth = 1;
      g.beginPath();
      f.poly.forEach((p, i) => (i ? g.lineTo(ox + p[0] * k, oy + p[1] * k) : g.moveTo(ox + p[0] * k, oy + p[1] * k)));
      g.closePath();
      g.fill();
      g.stroke();
    }
    return got.flat.length;
  }

  function css() {
    if (document.getElementById("qs3dCss")) return;
    const s = document.createElement("style");
    s.id = "qs3dCss";
    s.textContent =
      "#qs3d{position:fixed;inset:0;z-index:100050;background:rgba(0,0,0,.45);display:flex;align-items:center;justify-content:center;font:14px system-ui,sans-serif;color:#222}" +
      "#qs3d .box{background:#fff;border-radius:10px;width:min(960px,96vw);height:min(660px,94vh);display:flex;flex-direction:column;overflow:hidden}" +
      "#qs3d .hd{display:flex;align-items:center;gap:8px;padding:8px 12px;border-bottom:1px solid #ddd}" +
      "#qs3d .hd b{flex:1}" +
      "#qs3d button{min-height:36px;padding:0 12px;border:1px solid #0e6a60;border-radius:6px;background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qs3d .main{flex:1;display:flex;min-height:0}" +
      "#qs3d canvas{flex:3;min-width:0;min-height:0;width:100%;height:100%;touch-action:none;cursor:grab}" +
      "#qs3d .side{flex:2;min-width:0;border-left:1px solid #ddd;padding:8px 10px;overflow:auto}" +
      "#qs3d .bar{display:flex;flex-wrap:wrap;gap:6px;padding:8px 12px;border-top:1px solid #ddd;align-items:center}" +
      "#qs3d .chk{display:block;width:100%;text-align:left;font-weight:400;color:#222;border-color:#ccc;margin:4px 0;padding:6px 8px;height:auto;min-height:36px;white-space:normal}" +
      "#qs3d .chk.on{border-color:#c22;background:#fff3f3}" +
      "#qs3d .lg{display:flex;align-items:center;gap:6px;margin:3px 0}#qs3d .sw{width:12px;height:12px;border-radius:2px;border:1px solid #555;flex:none}" +
      "#qs3d .note{color:#555;font-size:12px;margin-top:8px}" +
      "@media (max-width:700px){#qs3d .main{flex-direction:column}#qs3d .side{border-left:0;border-top:1px solid #ddd;flex:none;max-height:38%}#qs3d canvas{flex:1}}";
    document.head.appendChild(s);
  }

  function esc(t) { return String(t).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }

  function side() {
    const el = box.querySelector(".side");
    if (!scene) { el.textContent = "Working…"; return; }
    let h = "<div><b>Page " + (scene.page + 1) + "</b>: " + scene.count + " measurement(s)" +
      (scene.size ? ", about " + Math.round(scene.size).toLocaleString() + " " + esc(scene.unit) + " across" : "") + ".</div>";
    h += "<div style='margin-top:8px'><b>Worth a look</b></div>";
    if (scene.checks.length) {
      scene.checks.forEach((c, i) => { h += "<button class='chk' data-c='" + i + "'>" + esc(c.text) + "</button>"; });
    } else {
      h += "<div class='note'>Nothing stands out. Turn the model and look for gaps and doubles yourself.</div>";
    }
    h += "<div style='margin-top:8px'><b>Items on this page</b></div>";
    for (const r of scene.legend) {
      h += "<div class='lg'><span class='sw' style='background:rgb(" + r.color.map((v) => Math.round(v * 255)).join(",") + ")'></span>" +
        esc(r.group) + " (" + r.n + " " + esc(r.types.join(", ")) + ")</div>";
    }
    h += "<div class='note'>A picture for checking only. Nothing here changes a quantity. Areas are slabs, lengths are walls at the height below, counts are posts.</div>";
    el.innerHTML = h;
    for (const b of el.querySelectorAll(".chk")) {
      b.onclick = () => {
        const i = Number(b.dataset.c), on = b.classList.contains("on");
        for (const o of el.querySelectorAll(".chk")) o.classList.remove("on");
        mark = on ? [] : scene.checks[i].m.slice();
        if (!on) b.classList.add("on");
        draw();
      };
    }
  }

  async function load() {
    const app = window.PDFViewerApplication;
    const page = ((app && app.page) || 1) - 1;
    const wall = Number(box.querySelector("[data-a=wall]").value) || 9;
    const walls = box.querySelector("[data-a=walls]").checked;
    const data = window.QSTakeoff ? window.QSTakeoff.data() : { v: 1, scales: [], marks: [] };
    scene = null; mark = [];
    side();
    try {
      const got = await window.QSPy.call("view3d", { data, page, wall, walls });
      scene = Object.assign({ page }, got);
    } catch (e) {
      scene = { page, faces: [], legend: [], checks: [], count: 0, size: 0, unit: "" };
      box.querySelector(".side").textContent = (e && e.message) || "The 3D view could not be made.";
      draw();
      return;
    }
    side();
    draw();
  }

  function close() {
    if (box) { box.remove(); box = null; }
    scene = null;
  }

  function look(y, p) { yaw = y; pitch = p; draw(); }

  function open() {
    css();
    close();
    box = document.createElement("div");
    box.id = "qs3d";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "3D Check View");
    box.innerHTML = "<div class='box'><div class='hd'><b>3D Check View</b><button data-a='close'>Close</button></div>" +
      "<div class='main'><canvas aria-label='The takeoff in 3D. Drag to turn.'></canvas><div class='side'></div></div>" +
      "<div class='bar'><button data-a='plan'>Plan</button><button data-a='corner'>Corner</button><button data-a='other'>Other Corner</button>" +
      "<button data-a='low'>Low</button><button data-a='in' aria-label='Zoom in'>+</button><button data-a='out' aria-label='Zoom out'>&minus;</button>" +
      "<label><input type='checkbox' data-a='walls' checked> Lengths as walls</label>" +
      "<label>Height <input data-a='wall' type='number' min='0.5' max='100' step='0.5' value='9' style='width:64px;height:32px'></label></div></div>";
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    const q = (a) => box.querySelector("[data-a=" + a + "]");
    q("close").onclick = close;
    q("plan").onclick = () => look(0, 90);
    q("corner").onclick = () => look(35, 35);
    q("other").onclick = () => look(215, 35);
    q("low").onclick = () => look(35, 15);
    q("in").onclick = () => { zoom = Math.min(8, zoom * 1.25); draw(); };
    q("out").onclick = () => { zoom = Math.max(0.3, zoom / 1.25); draw(); };
    q("walls").onchange = load;
    q("wall").onchange = load;
    const c = box.querySelector("canvas");
    c.addEventListener("pointerdown", (e) => { drag = [e.clientX, e.clientY]; c.setPointerCapture(e.pointerId); });
    c.addEventListener("pointermove", (e) => {
      if (!drag) return;
      yaw = (yaw + (e.clientX - drag[0]) * 0.5 + 360) % 360;
      pitch = Math.max(8, Math.min(90, pitch + (e.clientY - drag[1]) * 0.4));
      drag = [e.clientX, e.clientY];
      draw();
    });
    c.addEventListener("pointerup", () => { drag = null; });
    c.addEventListener("pointercancel", () => { drag = null; });
    c.addEventListener("wheel", (e) => { e.preventDefault(); zoom = Math.max(0.3, Math.min(8, zoom * (e.deltaY < 0 ? 1.15 : 0.87))); draw(); }, { passive: false });
    document.addEventListener("keydown", function esc3(e) {
      if (!box) { document.removeEventListener("keydown", esc3); return; }
      if (e.key === "Escape") close();
    });
    window.addEventListener("resize", () => { if (box) draw(); });
    document.body.appendChild(box);
    yaw = 35; pitch = 35; zoom = 1;
    q("close").focus();
    return load();
  }

  window.QS3D = { open, close, project, state: () => ({ yaw, pitch, zoom, mark: mark.slice(), scene }) };
})();
