// QuantiSheet on the web - Tool Chest (Dec 10). Saved takeoff tools you
// reuse with one tap: each is a name and a kind of measurement (length,
// area or count), as the desktop's Tool Chest (app/toolchest.py). Tap one
// and the takeoff panel measures under that name.
//
// - The desktop's own "Takeoff" set is always here (the tests compare
//   this list with toolchest.DEFAULT).
// - Your own tools are kept on this device (localStorage), in "My Tools".
// - A tool set file from a computer opens here: a .qstools file is read
//   on the page; a .btx goes through the desktop's own reader
//   (app/btx.py by web-py.js). My Tools saves as a .qstools file for the
//   computer. Nothing is uploaded.
//
// What a tool carries here is its name and kind. Its colour, line width,
// wall height, rise, depth and unit cost stay in the file and apply on a
// computer. A Wall Area tool measures a run at its wall height and a Volume
// tool an area at its depth (Dec 22). Markup tools (cloud, note, arrow,
// line, box, oval, callout; Dec 22) open the editing tools with the tool's
// colour, and what is drawn carries its width and subject. Tools neither
// can do (highlight, pen, polygon...) are listed, greyed, as "on a computer".
(function () {
  "use strict";
  const KEY = "qs-toolchest";
  const FORMAT = "quantisheet-tool-sets";
  const MINE = "My Tools";
  const KIND = { measure_length: "length", measure_polylength: "length",
                 measure_area: "area", count: "count",
                 // Dec 22: a run with its wall height, an area with its depth
                 measure_wall: "length", measure_volume: "area" };
  const KIND_TOOL = { length: "measure_polylength", area: "measure_area", count: "count" };
  // the desktop's markup tools (viewer.py TOOLS) the editing tools draw
  // (pen and highlight: PDF.js's own Draw and Highlight, Dec 22)
  const MARK = { add_cloud: "cloud", add_note: "note", arrow: "arrow", add_line: "line",
                 add_rect: "rect", add_ellipse: "ellipse", add_ink: "pen", add_highlight: "highlight",
                 add_polygon: "polygon", add_polyline: "polyline" };
  const MARK_WORD = { cloud: "cloud", note: "note", arrow: "arrow", line: "line", rect: "box",
                      ellipse: "oval", callout: "callout", pen: "pen", highlight: "highlight",
                      polygon: "polygon", polyline: "polyline" };
  const DEFAULT = { "Takeoff": [
    { name: "Interior Wall", tool: "measure_polylength", color: [0.85, 0.1, 0.1], subject: "Interior Wall" },
    { name: "Exterior Wall", tool: "measure_polylength", color: [0.1, 0.3, 0.85], subject: "Exterior Wall" },
    { name: "Flooring", tool: "measure_area", color: [0.2, 0.65, 0.2], subject: "Flooring" },
    { name: "Ceiling", tool: "measure_area", color: [0.55, 0.3, 0.75], subject: "Ceiling" },
    { name: "Doors", tool: "count", color: [0.9, 0.45, 0], subject: "Doors" },
    { name: "Outlets", tool: "count", color: [0.85, 0.1, 0.1], subject: "Outlets" },
    { name: "Light Fixtures", tool: "count", color: [0.75, 0.6, 0], subject: "Light Fixtures" }],
    // the desktop's Review set (toolchest.py DEFAULT, Dec 22)
    "Review": [
      { name: "Revision Cloud", tool: "add_cloud", color: [0.9, 0, 0], width: 2, subject: "Revision" },
      { name: "Question", tool: "add_note", color: [1, 0.8, 0], width: 1, subject: "Question" },
      { name: "Callout Arrow", tool: "arrow", color: [0.9, 0, 0], width: 2, subject: "Callout" },
      { name: "Hold Area", tool: "add_rect", color: [1, 0.5, 0], width: 2, subject: "Hold" },
      { name: "Approved Highlight", tool: "add_highlight", color: [0.4, 0.9, 0.4], width: 1, subject: "Approved" }] };
  let box = null, editing = false;

  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function tell(t) { if (window.QSWeb && window.QSWeb.tell) window.QSWeb.tell(t); }

  // a tool from a file or from storage, with only what a tool has; or null
  function clean(t) {
    if (!t || typeof t !== "object") return null;
    const name = String(t.name || "").trim().slice(0, 60);
    if (!name || typeof t.tool !== "string" || t.tool.length > 40) return null;
    const out = { name, tool: t.tool };
    for (const k of ["color", "fill"]) {
      const c = t[k];
      if (Array.isArray(c) && c.length === 3 && c.every((x) => typeof x === "number" && x >= 0 && x <= 1)) out[k] = c.slice();
    }
    for (const k of ["width", "opacity", "unit_cost"]) if (typeof t[k] === "number" && isFinite(t[k])) out[k] = t[k];
    for (const k of ["subject", "unit", "rise", "height", "openings", "depth", "line_style", "hatch", "layer"]) {
      if (typeof t[k] === "string" && t[k].trim()) out[k] = t[k].trim().slice(0, 60);
      else if (typeof t[k] === "number" && isFinite(t[k])) out[k] = t[k];
    }
    if (t.fields && typeof t.fields === "object" && !Array.isArray(t.fields)) {
      const f = {};
      for (const [k, v] of Object.entries(t.fields).slice(0, 30)) {
        if (typeof v === "string") f[String(k).slice(0, 40)] = v.slice(0, 120);
        else if (typeof v === "number" && isFinite(v)) f[String(k).slice(0, 40)] = v;
      }
      if (Object.keys(f).length) out.fields = f;
    }
    return out;
  }

  function cleanSets(sets) {
    const out = {};
    if (!sets || typeof sets !== "object" || Array.isArray(sets)) return out;
    for (const [name, items] of Object.entries(sets).slice(0, 50)) {
      const n = String(name).trim().slice(0, 60);
      if (!n || !Array.isArray(items)) continue;
      const tools = items.slice(0, 200).map(clean).filter(Boolean);
      if (tools.length) out[n] = tools;
    }
    return out;
  }

  function load() {
    try { return cleanSets((JSON.parse(localStorage.getItem(KEY) || "{}") || {}).sets); } catch (e) { return {}; }
  }
  function save(sets) {
    try { localStorage.setItem(KEY, JSON.stringify({ format: FORMAT, version: 1, sets })); return true; } catch (e) { return false; }
  }

  // {"sets": ...} from the text of a .qstools file; throws with a plain reason
  function parseFile(text) {
    let d;
    try { d = JSON.parse(text); } catch (e) { throw new Error("That file can't be read as a tool set."); }
    if (!d || d.format !== FORMAT || !d.sets || typeof d.sets !== "object") throw new Error("That file isn't a QuantiSheet tool set.");
    const sets = cleanSets(d.sets);
    if (!Object.keys(sets).length) throw new Error("That tool set file has no tools in it.");
    return sets;
  }

  function fileText(sets) { return JSON.stringify({ format: FORMAT, version: 1, sets }, null, 2); }

  function css() {
    if (document.getElementById("qsToolsCss")) return;
    const s = document.createElement("style");
    s.id = "qsToolsCss";
    s.textContent =
      "#qsTools2{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;align-items:center;justify-content:center}" +
      "#qsTools2 .box{background:#fff;border-radius:8px;width:min(560px,96vw);max-height:92vh;display:flex;flex-direction:column;" +
      "font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsTools2 .hd{display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid #d5dedc}" +
      "#qsTools2 .hd b{font-size:16px;margin-right:auto}" +
      "#qsTools2 .body{overflow:auto;padding:10px 14px;-webkit-overflow-scrolling:touch}" +
      "#qsTools2 h3{font-size:14px;margin:10px 0 6px;color:#4d5f5c}" +
      "#qsTools2 p{margin:0 0 10px}" +
      "#qsTools2 .set{display:flex;flex-wrap:wrap;gap:8px}" +
      "#qsTools2 button{min-height:44px;padding:0 14px;border:1px solid #0e6a60;border-radius:5px;background:#fff;color:#0e6a60;" +
      "font:600 15px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsTools2 button.t{display:inline-flex;align-items:center;gap:8px;color:#1d2b29;border-color:#9fb3af;text-align:left}" +
      "#qsTools2 button.t i{width:14px;height:14px;border-radius:50%;flex:none;border:1px solid rgba(0,0,0,.25)}" +
      "#qsTools2 button.t small{color:#4d5f5c;font-weight:400}" +
      "#qsTools2 button.t[disabled]{opacity:.55;cursor:default}" +
      "#qsTools2 button.t.del{border-color:#b3261e;color:#b3261e}" +
      "#qsTools2 .row{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0}" +
      "#qsTools2 .msg{min-height:20px;margin:10px 0 0;color:#0e6a60}" +
      "#qsTools2 .msg.warn{color:#b3261e}";
    document.head.appendChild(s);
  }

  function say(t, warn) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", !!warn);
  }

  function rgb(c) { return "rgb(" + (c || [0.4, 0.4, 0.4]).map((x) => Math.round(x * 255)).join(",") + ")"; }
  const WORD = { length: "length", area: "area", count: "count" };
  const TOOL_WORD = { measure_wall: "wall area", measure_volume: "volume" };

  function draw() {
    const mine = load();
    const all = Object.assign({}, DEFAULT, mine);
    const body = box.querySelector(".body");
    let h = "<p>Tap a tool to measure with it: the takeoff panel takes its name and starts the right kind of measurement.</p>";
    for (const [set, tools] of Object.entries(all)) {
      const own = !(set in DEFAULT);
      h += "<h3>" + esc(set) + "</h3><div class='set'>";
      tools.forEach((t, i) => {
        const kind = KIND[t.tool] || MARK[t.tool];
        if (editing && own) {
          h += "<button class='t del' data-del='" + esc(set) + "' data-i='" + i + "'>Remove " + esc(t.name) + "</button>";
        } else {
          h += "<button class='t' data-set='" + esc(set) + "' data-i='" + i + "'" + (kind ? "" : " disabled") + "><i style='background:" + rgb(t.color) +
            "'></i><span>" + esc(t.name) + " <small>" + (kind ? TOOL_WORD[t.tool] || WORD[kind] || MARK_WORD[kind] : "on a computer") + "</small></span></button>";
        }
      });
      h += "</div>";
    }
    h += "<div class='row'><button data-a='add'>Save the Name in Use as a Tool</button>" +
      "<button data-a='open'>Open a Tool Set File…</button>" +
      (Object.keys(mine).length ? "<button data-a='file'>Save My Tools as a File</button><button data-a='edit'>" +
        (editing ? "Done Removing" : "Remove Tools…") + "</button>" : "") + "</div>" +
      "<p class='msg' role='status'></p>" +
      "<p style='margin-top:10px;color:#4d5f5c;font-size:13px'>A tool here is a name and a kind of measurement. Its colour, wall height, rise, depth " +
      "and unit cost stay in the file and apply when the set is opened on a computer. Your tools are kept on this device.</p>";
    body.innerHTML = h;
    for (const b of body.querySelectorAll("button[data-set]")) b.onclick = () => pick(all[b.dataset.set][+b.dataset.i]);
    for (const b of body.querySelectorAll("button[data-del]")) {
      b.onclick = () => {
        const sets = load();
        const list = sets[b.dataset.del] || [];
        list.splice(+b.dataset.i, 1);
        if (!list.length) delete sets[b.dataset.del];
        save(sets);
        if (!Object.keys(sets).length) editing = false;
        draw();
      };
    }
    const on = (a, fn) => { const el = body.querySelector("[data-a=" + a + "]"); if (el) el.onclick = fn; };
    on("add", addCurrent);
    on("open", openFile);
    on("file", () => {
      const a = document.createElement("a");
      a.href = URL.createObjectURL(new Blob([fileText(load())], { type: "application/json" }));
      a.download = "My Tools.qstools";
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      say("Saved My Tools.qstools. On a computer: Tool Chest > Open Tool Set.");
    });
    on("edit", () => { editing = !editing; draw(); });
  }

  function pick(t) {
    if (MARK[t.tool]) return mark(t);
    const kind = KIND[t.tool];
    const T = window.QSTakeoff;
    if (!kind || !T || !T.takeWith) return;
    if (!window.PDFViewerApplication || !window.PDFViewerApplication.pdfDocument) { say("Open a PDF first.", true); return; }
    close();
    T.takeWith(t.subject || t.name, kind, t);
    tell((t.subject || t.name) + ": " + (t.tool === "measure_wall" ? "tap along the wall, then Done; it is taken off as wall area at the Wall height." :
      t.tool === "measure_volume" ? "tap each corner, then Done; it is taken off as volume at the Depth." :
      kind === "length" ? "tap along the run, then Done."
      : kind === "area" ? "tap each corner, then Done." : "tap each one."));
  }

  // a markup tool: the editing tools with its kind, colour, width and subject
  function mark(t) {
    const E = window.QSEdit;
    if (!window.PDFViewerApplication || !window.PDFViewerApplication.pdfDocument) { say("Open a PDF first.", true); return; }
    if (!E || !E.useTool) { say("The editing tools aren't ready yet. Try again in a moment.", true); return; }
    close();
    const k = MARK[t.tool];
    E.useTool(k, t);
    tell((t.subject || t.name) + ": " + (k === "note" ? "tap where the note goes, then type it." :
      k === "callout" ? "drag from what it points at to where the words go, then type them." :
      k === "line" || k === "arrow" ? "drag from one end to the other." : "drag a box around it.") +
      " On Save PDF it goes in as a PDF markup with its subject.");
  }

  // the name typed in the takeoff panel, saved as a tool of the kind picked
  function addCurrent() {
    const g = document.getElementById("qsGroup");
    const name = ((g && g.value) || "").trim().slice(0, 60);
    if (!name) { say("Type a name in the takeoff panel's Name box first, then save it here as a tool.", true); return; }
    const body = box.querySelector(".body");
    const row = document.createElement("div");
    row.className = "row";
    row.id = "qsToolKind";
    row.innerHTML = "<span style='align-self:center'>“" + esc(name) + "” measures a:</span>" +
      ["length", "area", "count"].map((k) => "<button data-k='" + k + "'>" + k[0].toUpperCase() + k.slice(1) + "</button>").join("");
    const old = body.querySelector("#qsToolKind");
    if (old) old.remove();
    body.querySelector(".msg").before(row);
    for (const b of row.querySelectorAll("button")) {
      b.onclick = () => {
        const sets = load();
        const list = sets[MINE] || (sets[MINE] = []);
        const at = list.findIndex((t) => t.name.toLowerCase() === name.toLowerCase());
        const tool = { name, tool: KIND_TOOL[b.dataset.k], subject: name };
        if (at >= 0) list[at] = tool; else list.push(tool);
        const ok = save(sets);
        draw();
        say(ok ? "Saved “" + name + "” in My Tools." : "This device would not keep it (storage is off or full).", !ok);
      };
    }
    row.querySelector("button").focus();
  }

  function openFile() {
    const i = document.createElement("input");
    i.type = "file";
    i.accept = ".qstools,.btx,application/json";
    i.style.display = "none";
    i.addEventListener("change", async () => {
      const f = (i.files || [])[0];
      i.remove();
      if (!f) return;
      try {
        let sets, skipped = 0;
        if (/\.btx$/i.test(f.name)) {
          if (f.size > 20e6) throw new Error("That file is too big to be a tool set.");
          say("Reading the .btx tool set…");
          const P = "/tmp/qs-toolset.btx";
          const r = await window.QSPy.call("toolset_read", { file: P }, { [P]: new Uint8Array(await f.arrayBuffer()) });
          sets = cleanSets(r.sets);
          skipped = r.skipped || 0;
        } else {
          if (f.size > 2e6) throw new Error("That file is too big to be a tool set.");
          sets = parseFile(await f.text());
        }
        const mine = load();
        for (const [n, tools] of Object.entries(sets)) mine[n in DEFAULT ? n + " (from file)" : n] = tools;
        const ok = save(mine);
        draw();
        const n = Object.values(sets).reduce((t, x) => t + x.length, 0);
        say((ok ? "Added " : "Shown for now (this device would not keep them): ") + n + " tool(s) in " + Object.keys(sets).length + " set(s)" +
          (skipped ? "; " + skipped + " .btx tool(s) have no match here" : "") + ".", !ok);
      } catch (e) {
        say((e && e.message) || "That file can't be read as a tool set.", true);
      }
    });
    document.body.appendChild(i);
    i.click();
  }

  function close() {
    if (box) { box.remove(); box = null; }
    editing = false;
  }

  function open() {
    css();
    close();
    box = document.createElement("div");
    box.id = "qsTools2";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Tool Chest");
    box.innerHTML = "<div class='box'><div class='hd'><b>Tool Chest</b><button data-a='close'>Close</button></div><div class='body'></div></div>";
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    box.querySelector("[data-a=close]").onclick = close;
    document.addEventListener("keydown", function esc2(e) {
      if (!box) { document.removeEventListener("keydown", esc2); return; }
      if (e.key === "Escape") close();
    });
    document.body.appendChild(box);
    draw();
    box.querySelector("[data-a=close]").focus();
  }

  window.QSTools = { open, close, DEFAULT, parseFile, fileText, load };
})();
