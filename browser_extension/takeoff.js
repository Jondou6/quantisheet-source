// Open in QuantiSheet: takeoff in the add-on's viewer: set a scale, click out lengths, areas and counts.
//
// What is drawn here is a working picture. The numbers shown are a
// preview. Nothing is written into the PDF: Open in QuantiSheet sends
// where the clicks were and the scale that was set, and QuantiSheet works
// the quantities out itself (app/webmarks.py), so a quantity only ever
// comes from one place.
(function () {
  const NS = "http://www.w3.org/2000/svg";
  const COLORS = { length: "#d91a1a", area: "#1a73d9", count: "#e68000",
                   cutout: "#1a73d9", angle: "#d91a1a",
                   radius: "#d91a1a", diameter: "#d91a1a" };
  // A named item keeps one colour, the same one QuantiSheet gives it
  // (app/webmarks.py PALETTE; the tests compare the two lists).
  const PALETTE = [[0.85, 0.1, 0.1], [0.1, 0.45, 0.85], [0.1, 0.6, 0.3],
                   [0.9, 0.5, 0.0], [0.55, 0.25, 0.75], [0.0, 0.6, 0.65],
                   [0.8, 0.2, 0.55], [0.45, 0.35, 0.15]];

  function colorFor(mark) {
    // a Tool Chest tool's own colour (Dec 11), else the item's colour
    if (okColor(mark.color) && mark.type !== "calibrate") {
      return "rgb(" + mark.color.map((v) => Math.round(v * 255)).join(",") +
        ")";
    }
    const name = mark.group || "";
    if (!name || mark.type === "cutout" || mark.type === "calibrate") {
      return COLORS[mark.type] || "#333";
    }
    let sum = 0;
    for (const ch of name) sum += ch.codePointAt(0);
    const c = PALETTE[sum % PALETTE.length];
    return "rgb(" + c.map((v) => Math.round(v * 255)).join(",") + ")";
  }

  function okColor(c) {
    return Array.isArray(c) && c.length === 3 &&
      c.every((v) => typeof v === "number" && v >= 0 && v <= 1);
  }

  // ---- Tool Chest (Dec 11): saved, named, coloured takeoff tools in
  // sets, the same .qstools files the desktop app saves and opens -----
  const TOOLSET_FORMAT = "quantisheet-tool-sets";
  // desktop tool id -> what can be clicked out here
  const WEB_KIND = { measure_length: "length", measure_polylength: "length",
                     measure_area: "area", count: "count",
                     // Dec 22: wall area (a run x its height) and volume (an
                     // area x its depth), as the desktop's Wall Area and Volume
                     measure_wall: "length", measure_volume: "area",
                     // Dec 23: Rectangle Area and Circle Area are areas
                     measure_rect: "area", measure_circle: "area" };
  // Dec 22: the desktop's markup tools the web app's editing tools draw
  // (web-edit.js QSEdit.useTool; not in the browser add-on, which has none)
  const WEB_MARK = { add_cloud: "cloud", add_note: "note", arrow: "arrow", add_line: "line",
                     add_rect: "rect", add_ellipse: "ellipse", add_ink: "pen", add_highlight: "highlight",
                     add_polygon: "polygon", add_polyline: "polyline" };
  function markKind(t) {
    return t && WEB_MARK[t.tool] && window.QSEdit && window.QSEdit.useTool ? WEB_MARK[t.tool] : null;
  }
  // the desktop's default sets (app/toolchest.py DEFAULT), the tools this
  // viewer can draw; the tests compare them
  const DEFAULT_SETS = {
    "Takeoff": [
      { name: "Interior Wall", tool: "measure_polylength",
        color: [0.85, 0.1, 0.1], subject: "Interior Wall" },
      { name: "Exterior Wall", tool: "measure_polylength",
        color: [0.1, 0.3, 0.85], subject: "Exterior Wall" },
      { name: "Flooring", tool: "measure_area", color: [0.2, 0.65, 0.2],
        subject: "Flooring" },
      { name: "Ceiling", tool: "measure_area", color: [0.55, 0.3, 0.75],
        subject: "Ceiling" },
      { name: "Doors", tool: "count", color: [0.9, 0.45, 0],
        subject: "Doors" },
      { name: "Outlets", tool: "count", color: [0.85, 0.1, 0.1],
        subject: "Outlets" },
      { name: "Light Fixtures", tool: "count", color: [0.75, 0.6, 0],
        subject: "Light Fixtures" }
    ]
  };
  const CHEST_KEY = "qs-toolchest";
  const RECENT_KEY = "qs-toolchest-recent";
  const RECENT_MAX = 6;

  // A tool from a file or storage, with only what a tool has, or null
  // (as app/toolchest.py clean_tool). Tools this viewer can't draw (a
  // wall area, a cloud...) are kept, so a set saved here loses nothing.
  function cleanTool(t) {
    if (!t || typeof t !== "object") return null;
    const name = String(t.name || "").trim().slice(0, 60);
    if (!name || typeof t.tool !== "string") return null;
    const out = { name, tool: t.tool.slice(0, 40) };
    for (const k of ["color", "fill"]) if (okColor(t[k])) out[k] = t[k].slice();
    for (const [k, lo, hi] of [["width", 0, 50], ["opacity", 0.05, 1],
                               ["unit_cost", 0, 1e9]]) {
      if (typeof t[k] === "number" && t[k] >= lo && t[k] <= hi) out[k] = t[k];
    }
    for (const k of ["subject", "unit", "rise", "height", "openings",
                     "depth", "line_style", "hatch", "layer"]) {
      if (typeof t[k] === "number" && ["rise", "height", "openings"].includes(k)) {
        out[k] = t[k];
      } else if (typeof t[k] === "string" && t[k].trim()) {
        out[k] = t[k].trim().slice(0, 60);
      }
    }
    if (t.fields && typeof t.fields === "object" && !Array.isArray(t.fields)) {
      const f = {};
      for (const [k, v] of Object.entries(t.fields).slice(0, 30)) {
        const key = String(k).trim().slice(0, 40);
        if (!key) continue;
        if (typeof v === "number" && isFinite(v)) f[key] = v;
        else if (typeof v === "string") f[key] = v.slice(0, 120);
      }
      if (Object.keys(f).length) out.fields = f;
    }
    return out;
  }

  // {sets, statuses, columns} from a .qstools file's text; throws Error
  // with a sentence to show when it isn't one
  function readSets(text) {
    let d;
    try { d = JSON.parse(text); } catch (e) {
      throw new Error("That file can't be read as a tool set.");
    }
    if (!d || d.format !== TOOLSET_FORMAT || !d.sets ||
        typeof d.sets !== "object") {
      throw new Error("That file isn't a QuantiSheet tool set.");
    }
    const sets = {};
    for (const [n, items] of Object.entries(d.sets).slice(0, 50)) {
      const name = String(n).trim().slice(0, 60);
      if (!name || !Array.isArray(items)) continue;
      const tools = items.slice(0, 200).map(cleanTool).filter(Boolean);
      if (tools.length) sets[name] = tools;
    }
    if (!Object.keys(sets).length) {
      throw new Error("That tool set file has no tools in it.");
    }
    const out = { sets };
    if (Array.isArray(d.statuses)) out.statuses = d.statuses.slice(0, 50);
    if (Array.isArray(d.columns)) out.columns = d.columns.slice(0, 40);
    return out;
  }

  function writeSets(chest, names) {
    const sets = {};
    for (const n of names) if (chest[n]) sets[n] = chest[n].map(cleanTool).filter(Boolean);
    return JSON.stringify({ format: TOOLSET_FORMAT, version: 1, sets }, null, 2);
  }

  // Can tool `t` restyle measurement `m` (Apply mode)? Only one of its
  // own kind: a length tool on a length.
  function fitsMark(t, m) {
    return !!t && !!m && WEB_KIND[t.tool] === m.type;
  }

  // give measurement m the tool's item name and colour
  function applyTool(t, m) {
    if (!fitsMark(t, m)) return false;
    m.group = String(t.subject || t.name).slice(0, 60);
    // a Wall Area tool gives a run its height, a Volume tool an area its
    // depth; a plain Length or Area tool takes them off
    delete m.h; delete m.d; delete m.r;
    const dm = toolDims(t);
    if (m.type === "length" && dm.r) m.r = dm.r;
    if (m.type === "length" && dm.h) m.h = dm.h;
    delete m.o; delete m.ou;
    if (m.type === "length" && dm.h && dm.ot) {
      const su = scaleFor(m.page) ? scaleFor(m.page).unit : "";
      const on = openingsOf(dm.ot, su);
      if (on > 0) { m.o = +on.toFixed(4); m.ou = su; }
    }
    if (m.type === "area" && dm.d) m.d = dm.d;
    if (okColor(t.color)) m.color = t.color.slice();
    else delete m.color;
    return true;
  }

  const chest = { sets: null, recent: [], set: "", apply: null, find: "" };

  function loadChest() {
    let got = null;
    try { got = JSON.parse(localStorage.getItem(CHEST_KEY) || "null"); } catch (e) { /* none */ }
    const sets = {};
    if (got && typeof got === "object") {
      for (const [n, items] of Object.entries(got)) {
        if (Array.isArray(items)) {
          const tools = items.map(cleanTool).filter(Boolean);
          if (tools.length) sets[n] = tools;
        }
      }
    }
    chest.sets = Object.keys(sets).length ? sets : JSON.parse(JSON.stringify(DEFAULT_SETS));
    try {
      const r = JSON.parse(localStorage.getItem(RECENT_KEY) || "[]");
      chest.recent = (Array.isArray(r) ? r : []).map(cleanTool).filter(Boolean)
        .slice(0, RECENT_MAX);
    } catch (e) { chest.recent = []; }
    if (!chest.sets[chest.set]) chest.set = Object.keys(chest.sets)[0] || "";
  }

  function saveChest() {
    try {
      localStorage.setItem(CHEST_KEY, JSON.stringify(chest.sets));
      localStorage.setItem(RECENT_KEY, JSON.stringify(chest.recent));
    } catch (e) { /* private window: kept for this page only */ }
  }

  function noteRecent(t) {
    chest.recent = [t].concat(chest.recent.filter((x) =>
      !(x.name === t.name && x.tool === t.tool))).slice(0, RECENT_MAX);
    saveChest();
  }

  const INCH = 72;                       // PDF points to the inch
  const PER_M = INCH / 0.0254;           // PDF points to the metre
  // name, points per unit, unit
  const PRESETS = [
    ['1/16" = 1\'-0"', INCH / 16, "ft"], ['3/32" = 1\'-0"', INCH * 3 / 32, "ft"],
    ['1/8" = 1\'-0"', INCH / 8, "ft"], ['3/16" = 1\'-0"', INCH * 3 / 16, "ft"],
    ['1/4" = 1\'-0"', INCH / 4, "ft"], ['3/8" = 1\'-0"', INCH * 3 / 8, "ft"],
    ['1/2" = 1\'-0"', INCH / 2, "ft"], ['3/4" = 1\'-0"', INCH * 3 / 4, "ft"],
    ['1" = 1\'-0"', INCH, "ft"], ['1 1/2" = 1\'-0"', INCH * 1.5, "ft"],
    ['3" = 1\'-0"', INCH * 3, "ft"],
    ['1" = 10\'', INCH / 10, "ft"], ['1" = 20\'', INCH / 20, "ft"],
    ['1" = 30\'', INCH / 30, "ft"], ['1" = 40\'', INCH / 40, "ft"],
    ['1" = 50\'', INCH / 50, "ft"], ['1" = 60\'', INCH / 60, "ft"],
    ['1" = 100\'', INCH / 100, "ft"],
    ["1:50", PER_M / 50, "m"], ["1:100", PER_M / 100, "m"],
    ["1:200", PER_M / 200, "m"], ["1:500", PER_M / 500, "m"]
  ];
  const UNITS = ["ft", "in", "yd", "m", "cm", "mm"];

  const state = {
    scales: {},          // page (from 0) -> { ppu, unit, name }
    regions: [],         // details at another scale: {page, name, pts: [corner, corner], sc}
    everyPage: null,     // a scale set for all pages, or null
    marks: [],           // { page, type, pts: [[x, y]...], group } PDF coords
    pageMult: {},        // page (from 0) -> how many times it counts (a typical floor)
    areas: [],           // Takeoff Areas (Dec 23): { page, name, pts: [[x, y], [x, y]] }
    standard: "none",    // the job's measurement standard (gap 31): nrm2 / cesmm / pomi
    tool: null,          // "length" | "area" | "count" | "calibrate" | null
    now: null            // the measurement being clicked out
  };
  let app = null;
  let panel = null;
  // where this PDF's takeoff is kept; the web version names each file
  // it opens (useKey), since its page address is the same for all of them
  let KEY = "qs-takeoff:" +
    (typeof location !== "undefined" ? location.search : "");

  // ---- measurement standards (gap 31, app/measure_standards.py) --------
  // A cut-out the job's standard leaves in isn't taken off its area: NRM2
  // masonry 0.50 m2 or less, finishes 1.00 m2 or less, formwork 5.00 m2
  // or less; POMI less than 1.00 m2 for any area, but an edge void always
  // comes off; CESMM has no area rule here. [limit m2, strict "less than"]
  const STD_VOIDS = {
    nrm2: { masonry: [0.50, false], finishes: [1.00, false], formwork: [5.00, false] },
    pomi: { "": [1.00, true] },
    cesmm: {}
  };
  const STD_SECTIONS = [
    ["paint", /paint|decorat|stain|coating|primer/i],
    ["formwork", /formwork|shutter|\bforms?\b/i],
    ["masonry", /brick|block|\bcmu\b|masonry|stone|veneer|walling/i],
    ["finishes", /plaster|drywall|gypsum|\bgwb\b|board|tile|carpet|floor|ceiling|finish|vinyl|\blvt\b|vct|screed|render|wall ?cover|terrazzo|epoxy|resilient|acoustic|act\b/i]
  ];
  const TO_M2 = { "m2": 1, "sq m": 1, "sf": 10.7639, "sq ft": 10.7639, "ft2": 10.7639,
                  "sy": 1.19599, "sq yd": 1.19599, "yd2": 1.19599, "sq in": 1550.0031, "in2": 1550.0031, "cm2": 10000 };
  function stdKeeps(std, group, unit, value, atEdge) {
    const t = STD_VOIDS[std];
    if (!t) return false;
    const sec = (STD_SECTIONS.find(([, rx]) => rx.test(group || "")) || [""])[0];
    const rule = (sec && t[sec]) || t[""];
    if (!rule || (atEdge && std === "pomi")) return false;
    const f = TO_M2[String(unit || "").trim().toLowerCase()];
    if (!f) return false;
    const m2 = value / f;
    return rule[1] ? m2 < rule[0] - 1e-9 : m2 <= rule[0] + 1e-9;
  }
  function cutAtEdge(cut, area) {
    const a = area.pts, n = a.length;
    const inside = (x, y) => {
      let c = false;
      for (let i = 0, j = n - 1; i < n; j = i++) {
        if ((a[i][1] > y) !== (a[j][1] > y) &&
            x < (a[j][0] - a[i][0]) * (y - a[i][1]) / ((a[j][1] - a[i][1]) || 1e-12) + a[i][0]) c = !c;
      }
      return c;
    };
    return cut.pts.some((p) => !inside(p[0], p[1]));
  }

  // ---- the arithmetic (also used by the tests) --------------------------
  function pathLength(pts) {
    let d = 0;
    for (let i = 1; i < pts.length; i++) {
      d += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
    }
    return d;
  }

  function polygonArea(pts) {
    let s = 0;
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length];
      s += a[0] * b[1] - b[0] * a[1];
    }
    return Math.abs(s) / 2;
  }

  // A length typed the way it is written on drawings: "20", "12.5 m",
  // "10'", "10' 6\"", "10'-6 1/2\"", "54\"", "4ft 6in". { value, unit }
  // (unit null when none was typed), or null when it isn't a length.
  function parseLength(text) {
    const s = String(text || "").replace(/[\u2018\u2019\u2032]/g, "'")
      .replace(/[\u201c\u201d\u2033]/g, '"').trim().toLowerCase();
    if (!s) return null;
    let m = /^(\d+(?:\.\d+)?)\s*(ft|in|yd|m|cm|mm)?$/.exec(s);
    if (m) return { value: parseFloat(m[1]), unit: m[2] || null };
    m = /^(?:(\d+(?:\.\d+)?)\s*(?:'|ft))?\s*-?\s*(?:(\d+(?:\.\d+)?)?(?:\s+(\d+)\/(\d+))?\s*(?:"|in))?$/
      .exec(s);
    if (!m || (m[1] === undefined && m[2] === undefined &&
               m[3] === undefined)) return null;
    let inches = parseFloat(m[2] || "0");
    if (m[3] && Number(m[4])) inches += Number(m[3]) / Number(m[4]);
    if (m[1] !== undefined) {
      return { value: parseFloat(m[1]) + inches / 12, unit: "ft" };
    }
    return inches > 0 ? { value: inches, unit: "in" } : null;
  }

  // ---- wall height and depth (Dec 22) -------------------------------------
  // kept on a measurement as {v, u} (as typed: 9' is {v: 9, u: "ft"}); a
  // plain number is in the sheet's unit
  const METRES = { ft: 0.3048, in: 0.0254, yd: 0.9144, m: 1, cm: 0.01, mm: 0.001 };
  function dimOf(text) {
    const got = parseLength(text);
    if (!got || !(got.value > 0) || got.value > 1e5) return null;
    return { v: +got.value.toFixed(4), u: got.unit && METRES[got.unit] ? got.unit : null };
  }
  function dimIn(dm, unit) {
    if (!dm || !(dm.v > 0)) return 0;
    if (!dm.u || dm.u === unit || !METRES[unit]) return dm.v;
    return dm.v * METRES[dm.u] / METRES[unit];
  }
  function dimText(dm) {
    if (!dm) return "";
    if (dm.u === "ft") {
      const ft = Math.floor(dm.v + 1e-9), inch = Math.round((dm.v - ft) * 12 * 100) / 100;
      return inch ? ft + "'-" + inch + '"' : ft + "'";
    }
    return dm.u === "in" ? dm.v + '"' : dm.v + (dm.u ? " " + dm.u : "");
  }
  // Openings typed as sizes, in square `unit`s, as the desktop reads them
  // (measure_extra.parse_openings): "3x7", "3x7 x2" or "2 x 3x7", several
  // with commas ("3'x7' x2, 6x4"), or a plain area ("42"). null if unreadable.
  function openingsOf(text, unit) {
    text = String(text == null ? "" : text).trim();
    if (!text) return 0;
    if (/^[\d,]*\.?\d+$/.test(text)) return Math.max(0, Number(text.replace(/,/g, "")));
    let total = 0;
    for (const part of text.split(/[;,]/)) {
      if (!part.trim()) continue;
      const g = /^\s*(?:(\d+)\s*[x@*]\s+)?(.+?)\s*[x\u00d7*]\s*(.+?)(?:\s*[x\u00d7*@]\s*(\d+))?\s*$/i.exec(part);
      if (!g) return null;
      const n = Number(g[1] || g[4] || 1), w = dimOf(g[2].trim()), h = dimOf(g[3].trim());
      if (!w || !h) return null;
      total += n * dimIn(w, unit) * dimIn(h, unit);
    }
    return total > 0 && total < 1e6 ? total : null;
  }
  function toolDims(t) {
    const out = {};
    if (t && t.tool === "measure_wall" && t.height != null) out.h = dimOf(String(t.height));
    if (t && t.tool === "measure_wall" && t.openings) out.ot = String(t.openings);
    if (t && t.tool === "measure_volume" && t.depth != null) out.d = dimOf(String(t.depth));
    if (t && WEB_KIND[t.tool] === "length" && t.rise != null && Number(t.rise) !== 0) out.r = dimOf(String(t.rise).replace("-", ""));
    return out;
  }
  // a roof pitch, rise in 12 (Dec 22): "6", "6/12", "6:12", "6 in 12",
  // "1/4" or "1/4:12"; null outside 0-12 (as app/roof.py parse_pitch)
  function pitchOf(text) {
    let t = String(text == null ? "" : text).trim().toLowerCase().replace(/"/g, "");
    if (!t) return null;
    const m12 = /^(.+?)\s*(?::|\/|in)\s*12$/.exec(t);
    if (m12) t = m12[1];
    let r = null, m;
    if ((m = /^(\d+)\s+(\d+)\s*\/\s*(\d+)$/.exec(t))) r = Number(m[3]) ? Number(m[1]) + Number(m[2]) / Number(m[3]) : null;
    else if ((m = /^(\d*\.?\d+)\s*\/\s*(\d*\.?\d+)$/.exec(t))) r = Number(m[2]) ? Number(m[1]) / Number(m[2]) : null;
    else if (/^\d*\.?\d+$/.test(t)) r = Number(t);
    return r != null && isFinite(r) && r > 0 && r <= 12 ? +r.toFixed(4) : null;
  }
  function slopeFactor(rise) { return Math.sqrt(1 + (rise / 12) * (rise / 12)); }

  // a volume's unit: cubic yards on a sheet in feet, cubic metres in metres
  function volumeOf(cubic, unit) {
    if (unit === "ft") return { value: cubic / 27, unit: "cu yd" };
    return { value: cubic, unit: "cu " + unit };
  }
  // what a measurement comes to, by its kind: {type, value, unit}
  function amount(m, sc) {
    // Radius / Diameter (Dec 23, as the desktop's): the one straight line
    if (m.type === "radius" || m.type === "diameter") {
      return { type: m.type, value: pathLength(realPts(m.pts.slice(0, 2), sc)) / sc.ppu, unit: sc.unit };
    }
    if (m.type === "length") {
      // a rise or drop (Dec 22): the vertical part of a run (a conduit or
      // pipe going up a wall), added to its plan length, as on a computer
      const len = pathLength(realPts(m.pts, sc)) / sc.ppu + dimIn(m.r, sc.unit);
      const h = dimIn(m.h, sc.unit);
      // less the openings typed for the run (sq ft of doors and windows), never below 0
      const op = h && m.o > 0 ? m.o * Math.pow(dimIn({ v: 1, u: m.ou || null }, sc.unit), 2) : 0;
      return h ? { type: "wall area", value: Math.max(0, len * h - op), unit: "sq " + sc.unit, len, op }
        : { type: "length", value: len, unit: sc.unit };
    }
    const a = polygonArea(realPts(m.pts, sc)) / (sc.ppu * sc.ppu);
    // a roof facet: the plan area on the slope (a pitch wins over a depth)
    if (m.type === "area" && m.p > 0) return { type: "roof area", value: a * slopeFactor(m.p), unit: "sq " + sc.unit, area: a };
    const d = m.type === "area" ? dimIn(m.d, sc.unit) : 0;
    if (d) { const v = volumeOf(a * d, sc.unit); return { type: "volume", value: v.value, unit: v.unit, area: a }; }
    return { type: m.type, value: a, unit: "sq " + sc.unit };
  }

  // The drawing scale a page's own words state, when they state exactly
  // one: { name, ppu, unit } or null. Offered, never applied by itself.
  function scaleInText(text) {
    const found = new Map();
    const s = String(text || "").replace(/[\u2018\u2019\u2032]/g, "'")
      .replace(/[\u201c\u201d\u2033]/g, '"');
    // 1/4" = 1'-0"   3/16"=1'-0"   1 1/2" = 1'-0"   3" = 1'-0"
    const arch = /(?:^|[\s:(=])(?:(\d{1,2})[ -])?(\d{1,2})(?:\/(\d{1,2}))?"\s*=\s*1'\s*-?\s*0"?/g;
    let m;
    while ((m = arch.exec(s))) {
      let inches;
      if (m[3] && Number(m[2]) >= Number(m[3])) continue;   // not "11/4"
      if (m[3]) inches = Number(m[1] || 0) + Number(m[2]) / Number(m[3]);
      else if (m[1]) continue;                 // "2 3" = ..." is not a scale
      else inches = Number(m[2]);
      if (inches > 0 && inches <= 12) found.set(inches.toFixed(5), inches);
    }
    // 1" = 20'    1"=40 ft
    const eng = /(?:^|[\s:(=])1"\s*=\s*(\d{1,4})\s*(?:'|ft\b|feet\b)(?!\s*-?\s*\d)/gi;
    while ((m = eng.exec(s))) {
      const feet = Number(m[1]);
      if (feet >= 2) found.set((1 / feet).toFixed(5), 1 / feet);
    }
    if (found.size !== 1) return null;
    const inches = [...found.values()][0];
    const ppu = INCH * inches;
    const known = PRESETS.find((p) => p[2] === "ft" &&
                               Math.abs(p[1] - ppu) < 1e-6);
    return { ppu, unit: "ft",
             name: known ? known[0] : (inches >= 1 / 12 + 1e-9
               ? inches + '" = 1\'-0"' : '1" = ' + Math.round(1 / inches) +
                 "'") };
  }

  // ---- snapping to the drawing ------------------------------------------
  // The ends of the lines a PDF page draws, in the page's own
  // coordinates, read from the viewer's record of what the page draws.
  // `ops` and `args` are that record; OPS names its codes.
  const SNAP_MOST = 400000;

  function times(m, n) {
    return [m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1],
            m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
            m[0] * n[4] + m[2] * n[5] + m[4],
            m[1] * n[4] + m[3] * n[5] + m[5]];
  }

  // Each end also carries (as .w and .len, which JSON leaves out) the
  // stroke width it is drawn with and the length of its line, both in
  // page units, so a zoomed-out click can prefer a wall's corner to a
  // dimension's tick (chief's buyer test, Dec 16).
  function lineEnds(ops, args, OPS) {
    const out = [];
    let m = [1, 0, 0, 1, 0, 0], lw = 1;
    const stack = [];
    const wide = () => lw * Math.sqrt(Math.abs(m[0] * m[3] - m[1] * m[2])) || 0;
    const add = (x, y) => {
      if (out.length >= SNAP_MOST) return null;
      const q = [m[0] * x + m[2] * y + m[4], m[1] * x + m[3] * y + m[5]];
      q.w = wide();
      q.len = 0;
      out.push(q);
      return q;
    };
    const join = (a, b) => {
      if (!a || !b) return;
      const d = Math.hypot(b[0] - a[0], b[1] - a[1]);
      if (d > a.len) a.len = d;
      if (d > b.len) b.len = d;
    };
    for (let i = 0; i < ops.length; i++) {
      const op = ops[i], a = args[i];
      if (op === OPS.save) {
        stack.push([m, lw]);
      } else if (op === OPS.restore) {
        if (stack.length) [m, lw] = stack.pop();
      } else if (op === OPS.transform) {
        m = times(m, a);
      } else if (OPS.setLineWidth !== undefined && op === OPS.setLineWidth && a) {
        lw = +a[0] || 0;
      } else if (OPS.setGState !== undefined && op === OPS.setGState && a && Array.isArray(a[0])) {
        for (const kv of a[0]) if (Array.isArray(kv) && kv[0] === "LW") lw = +kv[1] || 0;
      } else if (op === OPS.paintFormXObjectBegin) {
        stack.push([m, lw]);
        if (a && Array.isArray(a[0]) && a[0].length === 6) m = times(m, a[0]);
      } else if (op === OPS.paintFormXObjectEnd) {
        if (stack.length) [m, lw] = stack.pop();
      } else if (op === OPS.constructPath && a) {
        const kinds = a[0], n = a[1];
        let prev = null, first = null;
        for (let k = 0, j = 0; k < kinds.length; k++) {
          const kind = kinds[k] | 0;
          if (kind === OPS.rectangle) {
            const x = n[j++], y = n[j++], w = n[j++], h = n[j++];
            const c = [add(x, y), add(x + w, y), add(x + w, y + h), add(x, y + h)];
            for (let e = 0; e < 4; e++) join(c[e], c[(e + 1) % 4]);
            prev = first = null;
          } else if (kind === OPS.moveTo) {
            prev = first = add(n[j++], n[j++]);
          } else if (kind === OPS.lineTo) {
            const q = add(n[j++], n[j++]);
            join(prev, q);
            prev = q;
          } else if (kind === OPS.curveTo) {
            j += 4;
            const q = add(n[j++], n[j++]);           // where the curve ends
            join(prev, q);
            prev = q;
          } else if (kind === OPS.curveTo2 || kind === OPS.curveTo3) {
            j += 2;
            const q = add(n[j++], n[j++]);
            join(prev, q);
            prev = q;
          } else if (kind === OPS.closePath) {
            join(prev, first);
            prev = first;
          }
        }
      }
    }
    return out;
  }

  const CELL = 24;

  function gridOf(points) {
    const grid = new Map();
    for (const p of points) {
      const key = Math.floor(p[0] / CELL) + "," + Math.floor(p[1] / CELL);
      const cell = grid.get(key);
      if (cell) cell.push(p);
      else grid.set(key, [p]);
    }
    return grid;
  }

  // The drawn line end nearest to p within `reach`, or null.
  function nearest(grid, p, reach) {
    let best = null, d = reach;
    const cx = Math.floor(p[0] / CELL), cy = Math.floor(p[1] / CELL);
    const span = Math.ceil(reach / CELL);
    for (let x = cx - span; x <= cx + span; x++) {
      for (let y = cy - span; y <= cy + span; y++) {
        for (const q of grid.get(x + "," + y) || []) {
          const dist = Math.hypot(q[0] - p[0], q[1] - p[1]);
          if (dist <= d) {
            d = dist;
            best = q;
          }
        }
      }
    }
    return best;
  }

  // Zoomed out, the click's reach covers a lot of paper, and a dimension's
  // tick or a hatch line's end can sit nearer the pointer than the wall's
  // corner the click was for (chief's buyer test, Dec 16). Then the
  // heaviest lines within reach win, and of those a long line's end
  // before a short one's; the nearest of what is left is taken.
  const ZOOMED_OUT = 7;                // page units of reach (9 px at ~95%)
  function nearestDrawn(grid, p, reach) {
    if (reach <= ZOOMED_OUT) return nearest(grid, p, reach);
    const near = [];
    const cx = Math.floor(p[0] / CELL), cy = Math.floor(p[1] / CELL);
    const span = Math.ceil(reach / CELL);
    for (let x = cx - span; x <= cx + span; x++) {
      for (let y = cy - span; y <= cy + span; y++) {
        for (const q of grid.get(x + "," + y) || []) {
          const d = Math.hypot(q[0] - p[0], q[1] - p[1]);
          if (d <= reach) near.push([q, d]);
        }
      }
    }
    if (!near.length) return null;
    const most = Math.max(...near.map(([q]) => q.w || 0));
    let keep = near.filter(([q]) => (q.w || 0) >= most * 0.7);
    const long = keep.filter(([q]) => (q.len || 0) >= Math.max(reach, 18));
    if (long.length) keep = long;
    keep.sort((a, b) => a[1] - b[1]);
    return keep[0][0];
  }

  // With Shift held: p pulled onto the straight, level or 45-degree line
  // from the last corner clicked.
  function square(from, p) {
    const dx = p[0] - from[0], dy = p[1] - from[1];
    const len = Math.hypot(dx, dy);
    if (!len) return p;
    const step = Math.PI / 4;
    const ang = Math.round(Math.atan2(dy, dx) / step) * step;
    return [from[0] + len * Math.cos(ang), from[1] + len * Math.sin(ang)];
  }

  const snaps = new Map();             // page -> grid, or "loading"

  function loadSnaps(page) {
    if (snaps.has(page) || !app.pdfDocument || !window.pdfjsLib) return;
    snaps.set(page, "loading");
    app.pdfDocument.getPage(page + 1).then((p) => p.getOperatorList())
      .then((list) => snaps.set(page, gridOf(
        // a sheet with millions of drawing steps is left alone: reading
        // them all would hold the page up
        list.fnArray.length > 3000000 ? []
          : lineEnds(list.fnArray, list.argsArray, window.pdfjsLib.OPS))))
      .catch(() => snaps.set(page, new Map()));
  }

  // p moved onto a drawn line end (or one of the measurements' own
  // corners) when one is close; p itself when not, or when Snap is off.
  // A finger covers more of the screen than a mouse pointer, so a tap
  // reaches a little further for a line end (12 px; 20 pulled a phone
  // cut-out's corners onto nearby lines in a live test).
  // A cut-out's corners snap only to the measurements' own corners: inside
  // an area the drawing is thick with short line ends (hatching, ticks,
  // text) that pulled a phone cut-out's corners 3-7 px off and took 118 sq
  // ft for a 97.5 sq ft opening in live tests).
  function snap(page, p, px, ownOnly) {
    const on = panel && panel.querySelector("#qsSnap");
    if (on && !on.checked) return p;
    let reach = (px || 9) / (view(page).viewport.scale || 1);
    // zoomed out, 12 screen px is 75+ pt of paper: a cut-out corner moves
    // at most 12 pt (a Pixel cut-out corner jumped ~80 pt onto another
    // measurement's corner)
    if (ownOnly) reach = Math.min(reach, 12);
    const own = [];
    for (const m of state.marks) if (m.page === page) own.push(...m.pts);
    let best = nearest(gridOf(own), p, reach);
    if (ownOnly) return best ? [best[0], best[1]] : p;
    const grid = snaps.get(page);
    if (!grid) loadSnaps(page);
    else if (grid !== "loading") {
      const drawn = nearestDrawn(grid, p, best
        ? Math.hypot(best[0] - p[0], best[1] - p[1]) : reach);
      if (drawn) best = drawn;
    }
    return best ? [best[0], best[1]] : p;
  }

  // Where a click at p lands: squared up with Shift, else snapped.
  function aim(page, p, e) {
    const now = state.now;
    if (e && e.shiftKey && now && now.page === page && now.pts.length) {
      return square(now.pts[now.pts.length - 1], p);
    }
    return snap(page, p, e && e.pointerType === "touch" ? 12 : 9,
                (now ? now.type : state.tool) === "cutout");
  }

  // How far point p is from the line a-b.
  function nearLine(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const len = dx * dx + dy * dy;
    let k = len ? ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / len : 0;
    k = Math.max(0, Math.min(1, k));
    return Math.hypot(p[0] - (a[0] + k * dx), p[1] - (a[1] + k * dy));
  }

  function inside(p, pts) {
    let hit = false;
    for (let i = 0, j = pts.length - 1; i < pts.length; j = i++) {
      const a = pts[i], b = pts[j];
      if ((a[1] > p[1]) !== (b[1] > p[1]) &&
          p[0] < (b[0] - a[0]) * (p[1] - a[1]) / (b[1] - a[1]) + a[0]) {
        hit = !hit;
      }
    }
    return hit;
  }

  // The measurement on `page` under point `p` (the last drawn wins), or
  // -1. `reach` is how close counts as on it, in PDF points.
  function markAt(marks, page, p, reach) {
    for (let i = marks.length - 1; i >= 0; i--) {
      const m = marks[i];
      if (m.page !== page) continue;
      if (m.type === "count") {
        if (Math.hypot(p[0] - m.pts[0][0], p[1] - m.pts[0][1]) <= reach * 1.5) {
          return i;
        }
        continue;
      }
      const closed = m.type === "area" || m.type === "cutout";
      if (closed && inside(p, m.pts)) return i;
      const n = m.pts.length;
      const last = closed ? n : n - 1;
      for (let k = 0; k < last; k++) {
        if (nearLine(p, m.pts[k], m.pts[(k + 1) % n]) <= reach) return i;
      }
    }
    return -1;
  }

  // Offset Copy (Dec 10, as the desktop's): the points of a line parallel
  // to pts, d away. A run: d > 0 is left of the way it was drawn. A closed
  // shape: d > 0 outside, d < 0 inside; null when there is no room inside.
  // PDF coordinates (y up). Sharp corners are mitred, a hairpin cut short.
  const MITER = 4;
  function offsetPoints(pts, d, closed) {
    const P = [];
    for (const p of pts) {
      const q = P[P.length - 1];
      if (!q || Math.hypot(p[0] - q[0], p[1] - q[1]) > 1e-6) P.push([p[0], p[1]]);
    }
    if (closed && P.length > 3 &&
        Math.hypot(P[0][0] - P[P.length - 1][0], P[0][1] - P[P.length - 1][1]) < 1e-6) P.pop();
    const n = P.length;
    if (n < (closed ? 3 : 2) || !d) return null;
    const area2 = (pp) => pp.reduce((t, a, i) => {
      const b = pp[(i + 1) % pp.length];
      return t + a[0] * b[1] - b[0] * a[1];
    }, 0);
    // y up: a positive sum is anticlockwise, where left of travel is inside
    if (closed && area2(P) > 0) d = -d;
    const normals = [];
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const a = P[i], b = P[(i + 1) % n];
      const L = Math.hypot(b[0] - a[0], b[1] - a[1]);
      normals.push([-(b[1] - a[1]) / L, (b[0] - a[0]) / L]);
    }
    const out = [];
    for (let i = 0; i < n; i++) {
      let n1, n2;
      if (closed) { n1 = normals[(i - 1 + n) % n]; n2 = normals[i]; }
      else if (i === 0) n1 = n2 = normals[0];
      else if (i === n - 1) n1 = n2 = normals[n - 2];
      else { n1 = normals[i - 1]; n2 = normals[i]; }
      let bx = n1[0] + n2[0], by = n1[1] + n2[1], scale;
      const k = bx * n1[0] + by * n1[1];
      if (k < 2 / (MITER * MITER)) {
        const bl = Math.hypot(bx, by);
        if (bl < 1e-9) { bx = n1[0]; by = n1[1]; scale = d; }
        else { bx /= bl; by /= bl; scale = d * MITER; }
      } else {
        scale = d / k;
      }
      out.push([P[i][0] + bx * scale, P[i][1] + by * scale]);
    }
    if (closed) {
      if (area2(P) * area2(out) <= 0) return null;
      for (let i = 0; i < n; i++) {
        const a = P[i], b = P[(i + 1) % n], c = out[i], e = out[(i + 1) % n];
        if ((b[0] - a[0]) * (e[0] - c[0]) + (b[1] - a[1]) * (e[1] - c[1]) <= 0) return null;
      }
    }
    return out;
  }
  const FEET = { ft: 1, in: 1 / 12, yd: 3, m: 1 / 0.3048, cm: 1 / 30.48, mm: 1 / 304.8 };

  function scaleFor(page) {
    return state.scales[page] || state.everyPage || null;
  }

  // Detail regions (Dec 28, chief's takeoff brief): a box on the sheet
  // drawn at another scale (an enlarged plan, a section). A measurement
  // whose points are all inside one takes its scale; the sheet's own
  // scale stays as it is (the desktop's viewports).
  function cleanRegions(list) {
    return (Array.isArray(list) ? list : []).filter((r) => r && Number.isInteger(r.page) && Array.isArray(r.pts) &&
      r.pts.length >= 2 && r.pts.every((p) => Array.isArray(p) && isFinite(p[0]) && isFinite(p[1])) &&
      r.sc && r.sc.ppu > 0 && UNITS.includes(r.sc.unit))
      .map((r) => ({ page: r.page, name: String(r.name || "Detail").slice(0, 40), pts: r.pts.slice(0, 2).map((p) => [+p[0], +p[1]]),
        sc: { ppu: +r.sc.ppu, unit: r.sc.unit, name: String(r.sc.name || "").slice(0, 40) } }));
  }
  function regionAt(page, pts) {
    if (!pts || !pts.length) return null;
    for (const r of state.regions) {
      if (r.page !== page) continue;
      const x0 = Math.min(r.pts[0][0], r.pts[1][0]), x1 = Math.max(r.pts[0][0], r.pts[1][0]);
      const y0 = Math.min(r.pts[0][1], r.pts[1][1]), y1 = Math.max(r.pts[0][1], r.pts[1][1]);
      if (pts.every((p) => p[0] >= x0 && p[0] <= x1 && p[1] >= y0 && p[1] <= y1)) return r;
    }
    return null;
  }
  function scaleAt(page, pts) {
    const r = regionAt(page, pts);
    return r ? r.sc : scaleFor(page);
  }

  // Each measurement keeps the scale it was taken at (Dec 16, a buyer's
  // test: setting a page's scale again silently turned 120 ft into 30 ft).
  // One taken before the page had a scale takes the first one set; after
  // that, a new scale reaches it only when the person says Rescale.
  function scaleCopy(sc) {
    if (!sc) return null;
    const c = { ppu: sc.ppu, unit: sc.unit, name: sc.name || "" };
    if (sc.ppu_y > 0 && sc.ppu_y !== sc.ppu) { c.ppu_y = sc.ppu_y; c.y_axis = sc.y_axis === "x" ? "x" : "y"; }
    return c;
  }

  function sameScale(a, b) {
    if (!a || !b) return !a && !b;
    const near = (x, y) => Math.abs(x - y) <= 1e-9 * Math.max(Math.abs(x), Math.abs(y), 1);
    return near(a.ppu, b.ppu) && a.unit === b.unit &&
      near(a.ppu_y || a.ppu, b.ppu_y || b.ppu) && (a.y_axis || "y") === (b.y_axis || "y");
  }

  function markScale(m) {
    return (m && m.sc && m.sc.ppu > 0) ? m.sc : scaleAt(m.page, m.pts);
  }

  // measurements with no scale of their own take their page's (a new
  // one, or one made before the page had a scale)
  function stampScales() {
    for (const m of state.marks) {
      if (m.type === "count" || (m.sc && m.sc.ppu > 0)) continue;
      const sc = scaleAt(m.page, m.pts);
      if (sc) m.sc = scaleCopy(sc);
    }
  }

  // ---- Undo: every change to the takeoff, one at a time ----------------
  // (Dec 16, the buyer's test: Undo took off an earlier run.) Each change
  // keeps the takeoff as it was just before; Undo puts back the last one.
  const history = [];
  function remember() {
    history.push(JSON.stringify({ scales: state.scales, everyPage: state.everyPage,
                                  marks: state.marks, pageMult: state.pageMult, areas: state.areas, regions: state.regions }));
    if (history.length > 100) history.shift();
  }

  function undo() {
    if (state.now && state.now.pts.length) {
      state.now.pts.pop();
      if (!state.now.pts.length) state.now = null;
      drawAll();
      return "point";
    }
    const last = history.pop();
    if (!last) return "";
    const d = JSON.parse(last);
    state.scales = d.scales || {};
    state.everyPage = d.everyPage || null;
    state.marks = d.marks || [];
    state.pageMult = cleanMult(d.pageMult);
    state.areas = cleanAreas(d.areas);
    state.regions = cleanRegions(d.regions);
    if (state.pick >= state.marks.length) state.pick = -1;
    hideRescale();
    changed();
    return "change";
  }

  // A separate vertical scale set on a computer (sc.ppu_y, Dec 10: a
  // profile drawn stretched): the points in the real world's proportions,
  // so a length over sc.ppu comes out right whichever way it runs
  // (takeoff.real_pts on the desktop). One scale: the points as they are.
  function realPts(pts, sc) {
    if (!sc || !(sc.ppu_y > 0) || Math.abs(sc.ppu_y - sc.ppu) <= 1e-9 * sc.ppu) return pts;
    const k = sc.ppu / sc.ppu_y, side = sc.y_axis === "x";
    return pts.map((p) => (side ? [p[0] * k, p[1]] : [p[0], p[1] * k]));
  }

  // A preview only: QuantiSheet's own figure is the one that counts.
  function preview(mark) {
    if (mark.type === "count") return "";
    if (mark.type === "angle") return mark.pts.length >= 3 ? angleOf(mark.pts).toFixed(1) + "\u00b0" : "";
    const sc = markScale(mark);
    if (!sc) return "no scale";
    const am = amount(mark, sc);
    if (am.type === "wall area") {
      return am.len.toFixed(2) + " " + sc.unit + " x " + dimText(mark.h) + (am.op ? " less " + am.op.toFixed(1) + " " + am.unit + " openings" : "") +
        " = " + am.value.toFixed(2) + " " + am.unit + " wall";
    }
    if (am.type === "roof area") {
      return am.area.toFixed(2) + " sq " + sc.unit + " plan at " + mark.p + "/12 = " + am.value.toFixed(2) + " " + am.unit +
        (sc.unit === "ft" ? " (" + (am.value / 100).toFixed(2) + " squares)" : "");
    }
    if (am.type === "volume") {
      return am.area.toFixed(2) + " sq " + sc.unit + " x " + dimText(mark.d) + " deep = " + am.value.toFixed(2) + " " + am.unit;
    }
    if (mark.type === "radius" || mark.type === "diameter") {
      return (mark.type === "radius" ? "R " : "\u2300 ") + am.value.toFixed(2) + " " + sc.unit;
    }
    if (mark.type === "length") {
      return am.value.toFixed(2) + " " + sc.unit + (mark.r ? " (incl. " + dimText(mark.r) + " rise/drop)" : "");
    }
    return (mark.type === "cutout" ? "Cutout -" : "") +
      (polygonArea(realPts(mark.pts, sc)) / (sc.ppu * sc.ppu)).toFixed(2) +
      " sq " + sc.unit;
  }

  // The area a cut-out comes off: the smallest one on its page that its
  // middle is inside (the way QuantiSheet's own Cutout tool picks it).
  function areaOf(cut) {
    let cx = 0, cy = 0;
    for (const p of cut.pts) {
      cx += p[0] / cut.pts.length;
      cy += p[1] / cut.pts.length;
    }
    let best = null, size = Infinity;
    for (const m of state.marks) {
      if (m.type !== "area" || m.page !== cut.page ||
          !inside([cx, cy], m.pts)) continue;
      const a = polygonArea(m.pts);
      if (a < size) {
        size = a;
        best = m;
      }
    }
    return best;
  }

  // Typical Sheet (Dec 22, the desktop's Takeoff > Typical Sheet): how many
  // times a page's takeoff counts in the totals (a typical floor plan used
  // for floors 2-6 counts 5 times); 1 when not set
  // Set Typical Count (Dec 23, as the desktop's): one measurement standing
  // for N identical units (a typical hotel room x 200)
  function markMult(m) {
    const n = Number(m && m.mult);
    return n > 0 && n <= 1e6 ? n : 1;
  }
  function setMarkMult(i, n) {
    const m = state.marks[i];
    if (!m) return 0;
    n = Number(n);
    if (!(n > 0 && n <= 1e6)) return 0;
    if (markMult(m) === n) return n;
    remember();
    if (n === 1) delete m.mult; else m.mult = n;
    changed();
    return n;
  }
  function multOf(page) {
    const k = state.pageMult[page];
    return k > 0 ? k : 1;
  }

  function cleanMult(d) {
    const out = {};
    for (const [k, v] of Object.entries(d || {})) {
      const n = Number(v), p = Number(k);
      if (Number.isInteger(p) && p >= 0 && Number.isFinite(n) && n > 0 && n !== 1 && n <= 9999) out[p] = n;
    }
    return out;
  }

  function setPageMult(page, n) {
    n = Number(n);
    if (!Number.isFinite(n) || n <= 0) n = 1;
    n = Math.min(9999, Math.round(n * 1000) / 1000);
    if (multOf(page) === n) return n;
    remember();
    if (n === 1) delete state.pageMult[page];
    else state.pageMult[page] = n;
    changed();
    return n;
  }

  // byPage (Dec 16, a buyer's test: the quantities CSV had no sheet):
  // one row per page and name, each with its page
  function totals(byPage, list) {
    const rows = new Map();
    for (const m of (list || state.marks)) {
      if (m.type === "angle") continue;          // an angle is a check, not a quantity
      const sc = markScale(m);
      // a cut-out comes off its area's line; one outside every area is
      // shown on its own, because QuantiSheet will leave it out
      const of = m.type === "cutout" ? areaOf(m) : null;
      // a cut-out in an area with a depth comes off its volume
      const am = sc && m.type !== "count" && m.type !== "cutout" ? amount(m, sc) : null;
      const cutAm = of && sc ? amount(Object.assign({}, of, { pts: m.pts }), sc) : null;
      const type = of ? (cutAm ? cutAm.type : "area") : am ? am.type : m.type;
      const group = of ? of.group : m.group;
      const unit = type === "count" ? "ea"
        : type === "cutout" ? "not inside an area"
          : !sc ? "?" : (cutAm || am).unit;
      const key = (byPage ? m.page + "|" : "") + type + "|" + (group || "") + "|" + unit;
      const size = type === "count" ? 1 : !sc ? 0 : (cutAm || am) ? (cutAm || am).value
        : polygonArea(realPts(m.pts, sc)) / (sc.ppu * sc.ppu);
      const row = rows.get(key) || Object.assign({ type, group: group || "", unit,
                                     value: 0, n: 0 }, byPage ? { page: m.page } : {});
      // a typical sheet (Typical Sheet, Dec 22) counts its takeoff N times,
      // and a typical count (Dec 23) this one measurement N times
      const k = multOf(m.page) * markMult(m);
      // the job's standard leaves a small void in (gap 31)
      if (of && state.standard !== "none" && stdKeeps(state.standard, group, unit, size, cutAtEdge(m, of))) {
        rows.set(key, row);
        continue;
      }
      row.value += (of ? -size : size) * k;
      if (!of) row.n += type === "count" ? k : 1;
      rows.set(key, row);
    }
    return [...rows.values()];
  }

  // A measurement as a saved job carries it (data(): height, depth, pitch,
  // rise, openings) back to how this page keeps it (h, d, p, r, o), so a
  // job opened again keeps its wall heights and depths (Dec 22: they were
  // lost on Save Job and on opening)
  function fromSaved(m) {
    const dim = (v, u) => { const n = Number(v); return Number.isFinite(n) && n > 0 ? { v: n, u: typeof u === "string" ? u : "" } : null; };
    if (m.type === "length" && !m.h && m.height != null) { const h = dim(m.height, m.height_unit); if (h) m.h = h; }
    if (m.type === "length" && !m.r && m.rise != null) { const r = dim(m.rise, m.rise_unit); if (r) m.r = r; }
    if (m.type === "length" && m.h && !(m.o > 0) && Number(m.openings) > 0) { m.o = Number(m.openings); m.ou = typeof m.openings_unit === "string" ? m.openings_unit : ""; }
    if (m.type === "area" && !m.d && m.depth != null) { const dd = dim(m.depth, m.depth_unit); if (dd) m.d = dd; }
    if (m.type === "area" && !(m.p > 0) && Number(m.pitch) > 0) m.p = Number(m.pitch);
    if (m.revised === true) m.rv = true;
    if (m.mult != null && markMult(m) === 1) delete m.mult;
    for (const k of ["height", "height_unit", "rise", "rise_unit", "openings", "openings_unit", "depth", "depth_unit", "pitch", "revised"]) delete m[k];
    return m;
  }

  // What goes to QuantiSheet: clicks and scales, never a quantity.
  function data() {
    const scales = [];
    if (state.everyPage) {
      scales.push(Object.assign({ page: 0, all: true }, state.everyPage));
    }
    for (const [page, sc] of Object.entries(state.scales)) {
      scales.push(Object.assign({ page: Number(page), all: false }, sc));
    }
    const pm = Object.entries(state.pageMult).map(([k, n]) => ({ page: Number(k), n }));
    // Takeoff Areas made here (one that came from the PDF is in it already)
    const areas = state.areas.filter((a) => !a.desk).map((a) => ({ page: a.page, name: a.name,
                                                               pts: a.pts.map((p) => [p[0], p[1]]) }));
    const regions = state.regions.map((r) => ({ page: r.page, name: r.name, pts: r.pts.map((p) => [p[0], p[1]]), sc: scaleCopy(r.sc) }));
    return {
      v: 1, scales,
      ...(pm.length ? { page_mult: pm } : {}),
      ...(state.standard !== "none" ? { standard: state.standard } : {}),
      ...(areas.length ? { areas } : {}),
      ...(regions.length ? { regions } : {}),
      marks: state.marks.map((m) => Object.assign({
        page: m.page, type: m.type, group: m.group || "",
        pts: m.pts.map((p) => [p[0], p[1]])
      }, okColor(m.color) ? { color: m.color.slice() } : {},
      m.type !== "count" && m.sc && m.sc.ppu > 0 ? { sc: scaleCopy(m.sc) } : {},
      // Dec 22: a run's wall height, an area's depth, as typed (QuantiSheet
      // works the wall area and the volume out itself)
      m.type === "length" && m.h ? { height: m.h.v, height_unit: m.h.u || "" } : {},
      m.type === "length" && m.r ? { rise: m.r.v, rise_unit: m.r.u || "" } : {},
      m.type === "length" && m.h && m.o > 0 ? { openings: m.o, openings_unit: m.ou || "" } : {},
      m.type === "area" && m.d && !(m.p > 0) ? { depth: m.d.v, depth_unit: m.d.u || "" } : {},
      m.type === "area" && m.p > 0 ? { pitch: m.p } : {},
      // Slip Sheet put a revised drawing under it, not re-measured yet
      m.rv ? { revised: true } : {},
      markMult(m) !== 1 ? { mult: markMult(m) } : {}))
    };
  }

  // A PDF opened by its web address keeps its takeoff until it is sent
  // or cleared, even if the browser is closed; one the add-on is holding
  // (View here) keeps it for this browser session.
  function shelf() {
    return localStorage;
  }

  // Takeoff kept for a PDF the add-on was holding (View here) goes when
  // that PDF does: after a day. One kept for a PDF opened by its address
  // stays until it is cleared.
  function prune() {
    try {
      const old = Date.now() - 24 * 60 * 60 * 1000;
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const k = localStorage.key(i);
        // (the web version's takeoff, kept per file, stays until it is
        // cleared too: its keys start "qs-takeoff:file:")
        if (!k || !k.startsWith("qs-takeoff:") || /[?&]src=/.test(k) ||
            k.startsWith("qs-takeoff:file:")) {
          continue;
        }
        let at = 0;
        try {
          at = JSON.parse(localStorage.getItem(k)).at || 0;
        } catch (e) { /* not ours to read: removed */ }
        if (at < old) localStorage.removeItem(k);
      }
    } catch (e) { /* no storage here */ }
  }

  function keep() {
    if (offered) return;            // asked, not answered: the kept one stays
    try {
      if (!state.marks.length && !state.everyPage && !state.areas.length && !state.regions.length &&
          !Object.keys(state.scales).length && !Object.keys(state.pageMult).length) {
        shelf().removeItem(KEY);
        return;
      }
      shelf().setItem(KEY, JSON.stringify({
        at: Date.now(),
        scales: state.scales, everyPage: state.everyPage, marks: state.marks,
        pageMult: state.pageMult, areas: state.areas, regions: state.regions
      }));
    } catch (e) { /* private window: kept for this page only */ }
  }

  // Dec 16 (a buyer's test: reopening a PDF silently brought back old
  // measurements): what this browser kept for the file is offered, not
  // put back. Until the person answers, nothing new overwrites it; Bring
  // back adds it to whatever was done meanwhile, Start fresh forgets it.
  let offered = null;

  function kept() {
    prune();
    try {
      const got = JSON.parse(shelf().getItem(KEY) || "null");
      if (!got) return null;
      const marks = Array.isArray(got.marks) ? got.marks : [];
      const scales = got.scales || {};
      const pageMult = cleanMult(got.pageMult);
      const areas = cleanAreas(got.areas), regions = cleanRegions(got.regions);
      if (!marks.length && !got.everyPage && !areas.length && !regions.length && !Object.keys(scales).length && !Object.keys(pageMult).length) return null;
      return { at: got.at || 0, scales, everyPage: got.everyPage || null, marks, pageMult, areas, regions };
    } catch (e) { return null; }
  }

  function restore() {
    hideKept();
    const got = kept();
    if (got && !got.marks.length) {
      // only a scale was kept: a setting, not work - it comes back
      state.scales = got.scales;
      state.everyPage = got.everyPage;
      state.pageMult = got.pageMult || {};
      state.regions = got.regions || [];
      return;
    }
    offered = got;
    if (offered) offerKept(offered);
  }

  function bringBack() {
    const got = offered;
    hideKept();
    if (!got) return 0;
    remember();
    for (const [k, v] of Object.entries(got.scales)) {
      if (!(k in state.scales)) state.scales[k] = v;
    }
    if (!state.everyPage && got.everyPage) state.everyPage = got.everyPage;
    for (const [k, v] of Object.entries(got.pageMult || {})) {
      if (!(k in state.pageMult)) state.pageMult[k] = v;
    }
    state.marks = got.marks.concat(state.marks);
    state.areas = (got.areas || []).concat(state.areas);
    state.regions = (got.regions || []).concat(state.regions);
    stampScales();
    changed();
    if (panel) { dock(true); showPanel(); }
    return got.marks.length;
  }

  function startFresh() {
    hideKept();
    keep();
  }

  function hideKept() {
    offered = null;
    const b = typeof document !== "undefined" && document.getElementById("qsKept");
    if (b) b.remove();
  }

  function offerKept(got) {
    if (typeof document === "undefined") return;
    const b = document.createElement("div");
    b.id = "qsKept";
    b.setAttribute("role", "alertdialog");
    b.style.cssText = "position:fixed;left:50%;top:56px;transform:translateX(-50%);z-index:100000;" +
      "max-width:min(560px,94vw);background:#fff8dc;color:#222;border:1px solid #c9a400;border-radius:6px;" +
      "padding:10px 12px;font:14px system-ui,sans-serif;box-shadow:0 2px 10px rgba(0,0,0,.25)";
    const n = got.marks.length;
    const when = got.at ? new Date(got.at).toLocaleString() : "an earlier visit";
    const what = n + " measurement" + (n === 1 ? "" : "s");
    const t = document.createElement("div");
    t.id = "qsKeptWhat";
    t.textContent = "This browser kept " + what + " for this PDF from " + when +
      ". Bring " + (n === 1 ? "it" : "them") + " back?";
    const btn = "margin:8px 8px 0 0;padding:6px 12px;min-height:34px;font:inherit;cursor:pointer";
    const yes = document.createElement("button");
    yes.id = "qsKeptYes"; yes.textContent = "Bring back"; yes.style.cssText = btn + ";font-weight:600";
    const no = document.createElement("button");
    no.id = "qsKeptNo"; no.textContent = "Start fresh"; no.style.cssText = btn;
    yes.onclick = () => {
      const k = bringBack();
      say(k ? "Brought back " + k + " measurement" + (k === 1 ? "" : "s") + ". Undo takes them away." : "Brought back.");
    };
    no.onclick = () => { startFresh(); say("Started fresh. The kept measurements are forgotten."); };
    b.append(t, yes, no);
    document.body.appendChild(b);
  }

  // ---- drawing ----------------------------------------------------------
  function view(page) {
    return app.pdfViewer.getPageView(page);
  }

  function overlay(page) {
    const pv = view(page);
    if (!pv || !pv.div || !pv.viewport) return null;
    let svg = pv.div.querySelector("svg.qsTakeoff");
    if (!svg) {
      svg = document.createElementNS(NS, "svg");
      svg.setAttribute("class", "qsTakeoff");
      svg.style.cssText = "position:absolute;left:0;top:0;width:100%;" +
        "height:100%;z-index:50;overflow:visible";
      svg.addEventListener("click", (e) => onClick(e, page, svg));
      svg.addEventListener("dblclick", (e) => {
        e.preventDefault();
        // a Takeoff Area's corner tapped twice is still its first corner
        if (state.now && (state.now.type === "tarea" || state.now.type === "region" || state.now.type === "angle" || state.now.type === "radius" || state.now.type === "diameter" || state.now.arc || state.now.rect3)) return;
        finish();
      });
      svg.addEventListener("mousemove", (e) => onMove(e, page, svg));
      svg.addEventListener("mousedown", (e) => onDown(e, page, svg));
      svg.addEventListener("mouseup", () => onUp());
      svg.addEventListener("mouseleave", () => onUp());
      // a finger (Dec 1, the web version on phones and tablets): a tap
      // is a click already; dragging a corner with Move needs these
      svg.addEventListener("pointerdown", (e) => {
        if (e.pointerType === "touch") onDown(e, page, svg);
      });
      svg.addEventListener("pointermove", (e) => {
        if (e.pointerType === "touch" && state.drag) onMove(e, page, svg);
      });
      svg.addEventListener("pointerup", (e) => {
        if (e.pointerType === "touch") onUp();
      });
      pv.div.appendChild(svg);
    }
    // Move holds the page still under a finger; other tools leave a
    // finger free to scroll and pinch, and a tap lands at once
    svg.style.touchAction = state.tool === "move" ? "none" : "manipulation";
    svg.style.pointerEvents = state.tool ? "auto" : "none";
    svg.style.cursor = state.tool === "move" ? "move"
      : state.tool ? "crosshair" : "";
    return svg;
  }

  function toScreen(page, pt) {
    return view(page).viewport.convertToViewportPoint(pt[0], pt[1]);
  }

  function toPdf(page, svg, e) {
    const r = svg.getBoundingClientRect();
    return view(page).viewport.convertToPdfPoint(e.clientX - r.left,
                                                 e.clientY - r.top);
  }

  function el(name, attrs, text) {
    const n = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(attrs || {})) n.setAttribute(k, v);
    if (text !== undefined) n.textContent = text;
    return n;
  }

  // Captions (Dec 23, as the desktop's Takeoff > Captions): what the
  // labels say - "Name: quantity", the quantity only or the name only; a
  // shape being drawn always shows its quantity
  function captionMode() {
    const sel = panel && panel.querySelector("#qsCaption");
    const v = sel ? sel.value : "both";
    return v === "value" || v === "name" ? v : "both";
  }
  function captionOf(m, live) {
    const k = markMult(m);
    const mode = live ? "both" : captionMode(), q = preview(m) + (k !== 1 ? " x " + k + " typical" : "");
    if (!m.group) return q;
    return mode === "value" ? q : mode === "name" ? m.group : m.group + ": " + q;
  }

  function label(svg, at, text, color) {
    if (!text) return;
    const t = el("text", {
      x: at[0] + 6, y: at[1] - 6, fill: color, "font-size": 13,
      "font-family": "system-ui, sans-serif", "font-weight": 600,
      stroke: "#fff", "stroke-width": 3, "paint-order": "stroke"
    }, text);
    svg.appendChild(t);
  }

  function drawMark(svg, m, live, index) {
    // each measurement in its own group that names it, so a click on any
    // part of it (its label too) finds it (Erase, Copy As, the Tool Chest)
    if (index >= 0) {
      const g = el("g", { "data-mark": index });
      svg.appendChild(g);
      svg = g;
    }
    const pts = m.pts.map((p) => toScreen(m.page, p));
    const color = colorFor(m);
    // the drawing was revised under it (Slip Sheet, Dec 22): an orange
    // dashed halo until it is re-measured or marked checked
    if (m.rv && !live) {
      const halo = m.type === "count"
        ? el("circle", { cx: pts[0][0], cy: pts[0][1], r: 14 })
        : el(m.type === "length" ? "polyline" : "polygon", { points: pts.map((q) => q.join(",")).join(" ") });
      halo.setAttribute("fill", "none"); halo.setAttribute("stroke", "#e07b00");
      halo.setAttribute("stroke-width", "7"); halo.setAttribute("stroke-dasharray", "10 6");
      halo.setAttribute("stroke-opacity", "0.8"); halo.setAttribute("class", "qsRevised");
      svg.appendChild(halo);
    }
    if (m.type === "count") {
      const [x, y] = pts[0];
      svg.appendChild(el("circle", { cx: x, cy: y, r: 9, fill: color,
                                     "fill-opacity": 0.75, stroke: color }));
      svg.appendChild(el("text", {
        x, y: y + 4, "text-anchor": "middle", "font-size": 11,
        "font-family": "system-ui, sans-serif", "font-weight": 700
      }, String(m.n || "")));
      if (markMult(m) !== 1) label(svg, [x + 6, y], "x " + markMult(m), color);   // a typical count
      return;
    }
    const d = pts.map((p) => p.join(",")).join(" ");
    if ((m.type === "radius" || m.type === "diameter") && pts.length >= 2) {
      const [a, b] = pts, r = Math.hypot(b[0] - a[0], b[1] - a[1]) / (m.type === "radius" ? 1 : 2);
      const c = m.type === "radius" ? a : [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
      svg.appendChild(el("circle", { cx: c[0], cy: c[1], r, fill: "none", stroke: color,
                                     "stroke-width": 1.5, "stroke-dasharray": "6 4", class: "qsCircleOf" }));
    }
    if (m.type === "cutout" && pts.length > 2) {
      svg.appendChild(el("polygon", { points: d, fill: "#fff",
                                      "fill-opacity": 0.85, stroke: color,
                                      "stroke-width": 1.5,
                                      "stroke-dasharray": "5 3" }));
    } else if (m.type === "area" && pts.length > 2) {
      svg.appendChild(el("polygon", { points: d, fill: color,
                                      "fill-opacity": live ? 0.2 : 0.35,
                                      stroke: color, "stroke-width": 2 }));
    } else {
      svg.appendChild(el("polyline", {
        points: d, fill: "none", stroke: color, "stroke-width": 3.5,
        "stroke-opacity": 0.75, "stroke-linecap": "round",
        "stroke-dasharray": m.type === "calibrate" ? "6 4" : ""
      }));
    }
    // corner dots, but not round a Circle Area's 72-point outline (Dec 23)
    if (pts.length <= 24) for (const p of pts) {
      svg.appendChild(el("circle", { cx: p[0], cy: p[1], r: 3,
                                     fill: "#fff", stroke: color }));
    }
    if (!live && (m.type === "length" || m.type === "area" || m.type === "cutout") && pts.length <= 24) drawSides(svg, m, pts);
    if (m.type !== "calibrate") {
      label(svg, m.type === "angle" && pts.length >= 2 ? pts[1] : pts[pts.length - 1], captionOf(m, live), color);
    }
  }

  // Side Lengths (Dec 23): each side labelled with its real length, along
  // the side (as View > Side Lengths on a computer, app/sidelengths.py)
  function feetText(v, unit) {
    if (unit !== "ft") return v.toFixed(2) + " " + unit;
    let ft = Math.floor(v + 1e-9), inch = Math.round((v - ft) * 12 * 10) / 10;
    if (inch >= 12) { ft += 1; inch = 0; }
    return ft + "' " + inch + '"';
  }
  function drawSides(svg, m, pts) {
    const box = panel && panel.querySelector("#qsSides");
    if (!box || !box.checked) return;
    const sc = markScale(m);
    if (!sc) return;
    const real = realPts(m.pts, sc), n = pts.length, closed = m.type !== "length" && n > 2;
    for (let i = 0; i < (closed ? n : n - 1); i++) {
      const j = (i + 1) % n, a = pts[i], b = pts[j];
      if (Math.hypot(b[0] - a[0], b[1] - a[1]) < 30) continue;            // too short to label
      const len = Math.hypot(real[j][0] - real[i][0], real[j][1] - real[i][1]) / sc.ppu;
      let ang = Math.atan2(b[1] - a[1], b[0] - a[0]) * 180 / Math.PI;
      if (ang > 90) ang -= 180; else if (ang < -90) ang += 180;
      const x = (a[0] + b[0]) / 2, y = (a[1] + b[1]) / 2;
      svg.appendChild(el("text", { x, y: y - 5, "text-anchor": "middle", "font-size": 11, "font-weight": 700,
                                   "font-family": "system-ui, sans-serif", fill: "#005aaa", stroke: "#fff",
                                   "stroke-width": 3, "paint-order": "stroke", class: "qsSide",
                                   transform: "rotate(" + ang.toFixed(1) + " " + x.toFixed(1) + " " + y.toFixed(1) + ")" },
                              feetText(len, sc.unit)));
    }
  }

  // ---- Takeoff Areas (Dec 23) -------------------------------------------
  // Named boxes (Level 2, Building A, Phase 1): each measurement counts in
  // the area its middle is in - an area's centroid, a run's halfway point,
  // a count's spot - the smaller one where two overlap; as on a computer
  // (app/takeoffareas.py)
  const AREA_COLOR = "#1c59d9", NO_AREA = "Not in an area";
  function cleanAreas(list) {
    return (Array.isArray(list) ? list : []).filter((a) => a && Number.isInteger(a.page) && typeof a.name === "string" &&
      a.name.trim() && Array.isArray(a.pts) && a.pts.length >= 2 && a.pts.every((p) => Array.isArray(p) && isFinite(p[0]) && isFinite(p[1])))
      .map((a) => Object.assign({ page: a.page, name: a.name.trim().slice(0, 60), pts: a.pts.slice(0, 2).map((p) => [+p[0], +p[1]]) }, a.desk ? { desk: true } : {}));
  }
  function boxOf(a) {
    const [p, q] = a.pts;
    return { x0: Math.min(p[0], q[0]), y0: Math.min(p[1], q[1]), x1: Math.max(p[0], q[0]), y1: Math.max(p[1], q[1]) };
  }
  function drawArea(svg, a, i, live) {
    const s0 = toScreen(a.page, a.pts[0]), s1 = toScreen(a.page, a.pts[1]);
    const x = Math.min(s0[0], s1[0]), y = Math.min(s0[1], s1[1]);
    const g = el("g", i >= 0 ? { "data-area": i } : {});
    g.appendChild(el("rect", { x, y, width: Math.abs(s1[0] - s0[0]), height: Math.abs(s1[1] - s0[1]),
                               fill: live ? "rgba(28,89,217,.06)" : "none", stroke: AREA_COLOR, "stroke-width": 2,
                               "stroke-dasharray": "8 4" }));
    g.appendChild(el("text", { x: x + 6, y: y + 18, fill: AREA_COLOR, "font-size": 14, "font-weight": 700,
                               "font-family": "system-ui, sans-serif", stroke: "#fff", "stroke-width": 3,
                               "paint-order": "stroke" }, a.name));
    svg.appendChild(g);
  }
  const REGION_COLOR = "#c8102e";
  function drawRegion(svg, r, i, live) {
    const s0 = toScreen(r.page, r.pts[0]), s1 = toScreen(r.page, r.pts[1]);
    const x = Math.min(s0[0], s1[0]), y = Math.min(s0[1], s1[1]);
    const g = el("g", i >= 0 ? { "data-region": i } : {});
    g.appendChild(el("rect", { x, y, width: Math.abs(s1[0] - s0[0]), height: Math.abs(s1[1] - s0[1]),
                               fill: live ? "rgba(200,16,46,.05)" : "none", stroke: REGION_COLOR, "stroke-width": 1.5,
                               "stroke-dasharray": "3 3" }));
    g.appendChild(el("text", { x: x + 6, y: y + 16, fill: REGION_COLOR, "font-size": 12, "font-weight": 700,
                               "font-family": "system-ui, sans-serif", stroke: "#fff", "stroke-width": 3,
                               "paint-order": "stroke" }, r.name + " \u00b7 " + (r.sc.name || "")));
    svg.appendChild(g);
  }
  function regionEdgeAt(page, pt, reach, e) {
    const g = e && e.target && e.target.closest ? e.target.closest("[data-region]") : null;
    if (g && e.target.tagName === "text") return Number(g.getAttribute("data-region"));
    let best = -1, bestD = reach;
    state.regions.forEach((r, i) => {
      if (r.page !== page) return;
      const x0 = Math.min(r.pts[0][0], r.pts[1][0]), x1 = Math.max(r.pts[0][0], r.pts[1][0]);
      const y0 = Math.min(r.pts[0][1], r.pts[1][1]), y1 = Math.max(r.pts[0][1], r.pts[1][1]);
      const inX = pt[0] >= x0 - reach && pt[0] <= x1 + reach, inY = pt[1] >= y0 - reach && pt[1] <= y1 + reach;
      const d = Math.min(inY ? Math.abs(pt[0] - x0) : 1e9, inY ? Math.abs(pt[0] - x1) : 1e9,
                         inX ? Math.abs(pt[1] - y0) : 1e9, inX ? Math.abs(pt[1] - y1) : 1e9);
      if (d < bestD) { bestD = d; best = i; }
    });
    return best;
  }
  function areaEdgeAt(page, pt, reach, e) {
    const g = e && e.target && e.target.closest ? e.target.closest("[data-area]") : null;
    if (g && e.target.tagName === "text") return Number(g.getAttribute("data-area"));
    let best = -1, bestD = reach;
    state.areas.forEach((a, i) => {
      if (a.page !== page) return;
      const b = boxOf(a);
      const inX = pt[0] >= b.x0 - reach && pt[0] <= b.x1 + reach, inY = pt[1] >= b.y0 - reach && pt[1] <= b.y1 + reach;
      if (!inX || !inY) return;
      const d = Math.min(inY ? Math.abs(pt[0] - b.x0) : 1e9, inY ? Math.abs(pt[0] - b.x1) : 1e9,
                         inX ? Math.abs(pt[1] - b.y0) : 1e9, inX ? Math.abs(pt[1] - b.y1) : 1e9);
      if (d <= bestD) { best = i; bestD = d; }
    });
    return best;
  }
  function markSpot(m) {
    const p = m.pts;
    if ((m.type === "area" || m.type === "cutout") && p.length >= 3) {
      let a = 0, cx = 0, cy = 0;
      for (let i = 0; i < p.length; i++) {
        const q = p[i], r = p[(i + 1) % p.length], c = q[0] * r[1] - r[0] * q[1];
        a += c; cx += (q[0] + r[0]) * c; cy += (q[1] + r[1]) * c;
      }
      if (Math.abs(a) > 1e-9) return [cx / (3 * a), cy / (3 * a)];
      return [p.reduce((s, q) => s + q[0], 0) / p.length, p.reduce((s, q) => s + q[1], 0) / p.length];
    }
    if (m.type === "length" && p.length >= 2) {
      let left = pathLength(p) / 2;
      for (let i = 1; i < p.length; i++) {
        const d = Math.hypot(p[i][0] - p[i - 1][0], p[i][1] - p[i - 1][1]);
        if (d >= left && d > 0) { const k = left / d; return [p[i - 1][0] + (p[i][0] - p[i - 1][0]) * k, p[i - 1][1] + (p[i][1] - p[i - 1][1]) * k]; }
        left -= d;
      }
      return p[p.length - 1];
    }
    return p[0];
  }
  function areaFor(m) {
    const pt = markSpot(m);
    let best = null, bestA = Infinity;
    for (const a of state.areas) {
      if (a.page !== m.page) continue;
      const b = boxOf(a);
      if (pt[0] >= b.x0 && pt[0] <= b.x1 && pt[1] >= b.y0 && pt[1] <= b.y1) {
        const s = (b.x1 - b.x0) * (b.y1 - b.y0);
        if (s < bestA) { best = a.name; bestA = s; }
      }
    }
    return best || NO_AREA;
  }
  // {cols, lines: [{group, type, unit, by: {area: value}, total}]} from the
  // same totals the panel shows, one measurement at a time
  function byArea() {
    const names = [];
    for (const a of state.areas) if (!names.includes(a.name)) names.push(a.name);
    const lines = new Map(), used = new Set();
    for (const m of state.marks) {
      const r = totals(false, [m])[0];
      if (!r || r.type === "cutout" || r.unit.startsWith("?")) continue;
      // a cut-out counts (taken off) where its area counts
      const of = m.type === "cutout" ? areaOf(m) : null;
      const area = areaFor(of || m);
      used.add(area);
      const key = r.type + "|" + r.group + "|" + r.unit;
      const ln = lines.get(key) || { group: r.group, type: r.type, unit: r.type === "count" ? "ea" : r.unit, by: {}, total: 0 };
      const v = r.type === "count" ? r.n : r.value;
      ln.by[area] = (ln.by[area] || 0) + v;
      ln.total += v;
      lines.set(key, ln);
    }
    const cols = names.filter((n) => used.has(n)).concat(used.has(NO_AREA) ? [NO_AREA] : []);
    return { cols, lines: [...lines.values()].sort((a, b) => (a.group || "").localeCompare(b.group || "")) };
  }
  function areasCsv() {
    const { cols, lines } = byArea();
    const cell = (v) => { let t = String(v === null || v === undefined ? "" : v); if (/^[=+\-@\t\r]/.test(t)) t = "'" + t; return '"' + t.replace(/"/g, '""') + '"'; };
    const fmt = (v, type) => type === "count" ? String(Math.round(v)) : v.toFixed(2);
    const out = [["Item", "Unit"].concat(cols, ["Total"])];
    for (const ln of lines) out.push([ln.group || "(no name)", ln.unit].concat(cols.map((c) => c in ln.by ? fmt(ln.by[c], ln.type) : ""), [fmt(ln.total, ln.type)]));
    return out.map((r) => r.map(cell).join(",")).join("\r\n") + "\r\n";
  }

  function draw(page) {
    const svg = overlay(page);
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    state.areas.forEach((a, i) => { if (a.page === page) drawArea(svg, a, i, false); });
    state.regions.forEach((r, i) => { if (r.page === page) drawRegion(svg, r, i, false); });
    if (state.now && state.now.type === "region" && state.now.page === page && state.hover && state.hover.page === page) {
      drawRegion(svg, { page, name: state.now.name, sc: state.now.sc, pts: [state.now.pts[0], state.hover.pt] }, -1, true);
    }
    if (state.now && state.now.type === "tarea" && state.now.page === page && state.hover && state.hover.page === page) {
      drawArea(svg, { page, name: state.now.name, pts: [state.now.pts[0], state.hover.pt] }, -1, true);
    }
    const n = {};
    state.marks.forEach((m, i) => {
      if (m.type === "count") {
        const key = m.page + "|" + (m.group || "");
        n[key] = (n[key] || 0) + 1;
        m.n = n[key];
      }
      // Show Only This Item (Dec 23, as the desktop's): the others hide
      if (m.page === page && (state.only == null || (m.group || "") === state.only)) drawMark(svg, m, false, i);
    });
    if (state.tool && state.tool !== "erase" && state.tool !== "move" && state.tool !== "apply" &&
        state.at &&
        state.at.page === page) {
      const [x, y] = toScreen(page, state.at.pt);
      svg.appendChild(el("rect", { x: x - 4, y: y - 4, width: 8, height: 8,
                                   fill: "none", stroke: "#bd2322",
                                   "stroke-width": 1.5 }));
    }
    if (state.now && state.now.type !== "tarea" && state.now.type !== "region" && state.now.page === page && state.now.pts.length) {
      const live = Object.assign({}, state.now);
      if (state.hover && state.hover.page === page) {
        live.pts = live.pts.concat([state.hover.pt]);
      }
      if (live.arc && live.pts.length >= 3) live.pts = arcPoints(live.pts[0], live.pts[1], live.pts[2]);
      if (live.rect3 && live.pts.length >= 3) live.pts = rect3Points(live.pts[0], live.pts[1], live.pts[2]);
      drawMark(svg, live, true);
    }
  }

  function drawAll() {
    if (!app || !app.pdfViewer) return;
    for (let p = 0; p < app.pagesCount; p++) {
      const pv = view(p);
      if (pv && pv.div && pv.viewport && pv.renderingState !== 0) draw(p);
      else if (pv && pv.div && pv.div.querySelector("svg.qsTakeoff")) draw(p);
    }
    showPanel();
  }

  // ---- clicking ---------------------------------------------------------
  function group() {
    const g = panel && panel.querySelector("#qsGroup");
    return g ? g.value.trim().slice(0, 60) : "";
  }

  // Move: drag a corner of a measurement to where it should be.
  function cornerAt(marks, page, p, reach) {
    let best = null, d = reach;
    marks.forEach((m, i) => {
      if (m.page !== page) return;
      m.pts.forEach((q, k) => {
        const dist = Math.hypot(q[0] - p[0], q[1] - p[1]);
        if (dist <= d) {
          d = dist;
          best = { mark: i, corner: k };
        }
      });
    });
    return best;
  }

  function onDown(e, page, svg) {
    if (state.tool !== "move") return;
    e.preventDefault();
    const hit = cornerAt(state.marks, page, toPdf(page, svg, e),
                         9 / (view(page).viewport.scale || 1));
    state.drag = hit ? Object.assign({ page }, hit) : null;
    if (state.drag) remember();
  }

  function onUp() {
    if (!state.drag) return;
    state.drag = null;
    changed();
  }

  // The measurement a click or tap lands on: the drawn line, the shape,
  // the count's dot or the label clicked; or the nearest one within reach
  // (Dec 16, a buyer's test: Erase "did nothing" when the click was on the
  // label or just off the line). A finger gets more reach than a mouse.
  const REACH_MOUSE = 10, REACH_TOUCH = 18;
  function clickedMark(e, page, pt) {
    const g = e && e.target && e.target.closest ? e.target.closest("[data-mark]") : null;
    const at = g ? Number(g.getAttribute("data-mark")) : -1;
    if (at >= 0 && state.marks[at] && state.marks[at].page === page) return at;
    const reach = e && e.pointerType === "touch" ? REACH_TOUCH : REACH_MOUSE;
    return markAt(state.marks, page, pt, reach / (view(page).viewport.scale || 1));
  }

  function onClick(e, page, svg) {
    if (!state.tool || state.tool === "move") return;
    e.preventDefault();
    e.stopPropagation();
    let pt = toPdf(page, svg, e);
    if (state.tool !== "erase" && state.tool !== "apply" && state.tool !== "copy") pt = aim(page, pt, e);
    if (state.tool === "erase") {
      const i = clickedMark(e, page, pt);
      if (i >= 0) {
        remember();
        state.marks.splice(i, 1);
        changed();
        return;
      }
      // a Takeoff Area: tap its name or its edge
      const reach = (e && e.pointerType === "touch" ? REACH_TOUCH : REACH_MOUSE) / (view(page).viewport.scale || 1);
      const ai = areaEdgeAt(page, pt, reach, e);
      if (ai >= 0) {
        if (state.areas[ai].desk) { say("That Takeoff Area was drawn on a computer: change it in QuantiSheet there."); return; }
        remember();
        state.areas.splice(ai, 1);
        changed();
        return;
      }
      // a detail region: tap its name or its edge
      const ri = regionEdgeAt(page, pt, reach, e);
      if (ri >= 0) {
        remember();
        const r = state.regions.splice(ri, 1)[0];
        changed();
        say(r.name + " taken off: measurements there use the page's scale again (those already taken keep theirs).");
      }
      return;
    }
    if (state.tool === "region") {
      // a detail at another scale (Dec 28): one corner, then the opposite
      const pick = panel && panel.querySelector("#qsRegionScale");
      const ps = PRESETS[+((pick && pick.value) || 6)] || PRESETS[6];
      if (!state.now || state.now.page !== page || state.now.type !== "region") {
        const n = state.regions.filter((r) => r.page === page).length + 1;
        state.now = { page, type: "region", pts: [pt], name: "Detail " + n, sc: { ppu: ps[1], unit: ps[2], name: ps[0] } };
        draw(page);
        return;
      }
      const a = state.now.pts[0], now = state.now;
      state.now = null;
      state.hover = null;
      if (Math.abs(pt[0] - a[0]) < 2 || Math.abs(pt[1] - a[1]) < 2) { draw(page); return; }
      remember();
      state.regions.push({ page, name: now.name, pts: [[a[0], a[1]], [pt[0], pt[1]]], sc: now.sc });
      changed();
      say(now.name + " (" + now.sc.name + ") added: what you measure inside it uses that scale. The page's own scale stays.");
      return;
    }
    if (state.tool === "tarea") {
      // Takeoff Area (Dec 23): a named box, one corner then the opposite
      const box = panel && panel.querySelector("#qsAreaName");
      const name = ((box && box.value) || "").replace(/\s+/g, " ").trim().slice(0, 60);
      if (!name) { say("Type the area's name first (Level 2, Building A, Phase 1), then click two corners."); if (box) box.focus(); return; }
      if (!state.now || state.now.page !== page || state.now.type !== "tarea") {
        state.now = { page, type: "tarea", pts: [pt], name };
        draw(page);
        return;
      }
      const a = state.now.pts[0];
      state.now = null;
      state.hover = null;
      if (Math.abs(pt[0] - a[0]) < 2 || Math.abs(pt[1] - a[1]) < 2) { draw(page); return; }
      remember();
      state.areas.push({ page, name, pts: [[a[0], a[1]], [pt[0], pt[1]]] });
      changed();
      say("Takeoff Area \"" + name + "\" added. Measurements whose middle is inside it count under that name.");
      return;
    }
    if (state.tool === "apply") {
      // Apply mode: a tapped measurement takes the tool's name and colour
      const i = clickedMark(e, page, pt);
      if (i < 0) return;
      remember();
      if (applyTool(chest.apply, state.marks[i])) {
        changed();
        say("Now " + state.marks[i].group + ". Tap another, or tap the " +
            "tool again to stop.");
      } else {
        history.pop();                   // nothing changed
        const k = WEB_KIND[chest.apply.tool] || "";
        const an = k === "area" ? "an " : "a ";
        say(an.charAt(0).toUpperCase() + an.slice(1) + k + " tool only " +
            "goes on " + an + k + " measurement.");
      }
      return;
    }
    if (state.tool === "copy") {
      const i = clickedMark(e, page, pt);
      const m = i >= 0 ? state.marks[i] : null;
      state.pick = m && (m.type === "length" || m.type === "area" || m.type === "count") ? i : -1;
      showCopy();
      return;
    }
    if (state.tool === "count") {
      remember();
      state.marks.push(withColor({ page, type: "count", pts: [pt],
                                   group: group() }));
      changed();
      return;
    }
    if (state.tool === "radius" || state.tool === "diameter") {
      // Radius / Diameter (Dec 23, as the desktop's): the center then the
      // edge, or across the circle; a length of its own kind
      if (!state.now || state.now.page !== page || state.now.type !== state.tool) {
        state.now = withColor({ page, type: state.tool, pts: [pt], group: group() });
        draw(page);
        hint();
        return;
      }
      if (e.detail > 1) return;
      state.now.pts.push(pt);
      if (pathLength(state.now.pts) < 2) { cancel(); return; }
      finish();
      return;
    }
    if (state.tool === "angle") {
      // Angle (Dec 23, as the desktop's Takeoff > Angle): one end, the
      // corner, the other end; the angle shows on the drawing (no scale needed)
      if (!state.now || state.now.page !== page || state.now.type !== "angle") {
        state.now = withColor({ page, type: "angle", pts: [pt], group: group() });
        draw(page);
        hint();
        return;
      }
      if (e.detail > 1) return;
      state.now.pts.push(pt);
      if (state.now.pts.length >= 3) {
        const deg = angleOf(state.now.pts);
        if (!(deg > 0.5 && deg < 179.5)) { cancel(); say("The three taps must not be on one line."); return; }
        finish();
        return;
      }
      draw(page);
      hint();
      return;
    }
    if (state.tool === "rect3") {
      // Angled Rectangle (Dec 23): two corners along one side, then a point
      // on the opposite side; an ordinary area with four corners
      if (!state.now || state.now.page !== page || state.now.type !== "area" || !state.now.rect3) {
        state.now = withDims(withColor({ page, type: "area", pts: [pt], rect3: true, group: group() }));
        draw(page);
        hint();
        return;
      }
      if (e.detail > 1) return;
      state.now.pts.push(pt);
      if (state.now.pts.length >= 3) {
        const [a, b, c] = state.now.pts;
        state.now.pts = rect3Points(a, b, c);
        delete state.now.rect3;
        if (Math.abs(polygonArea(state.now.pts)) < 1) { cancel(); say("The third tap must be off the first side."); return; }
        finish();
        return;
      }
      draw(page);
      hint();
      return;
    }
    if (state.tool === "arc") {
      // Arc Length (Dec 23): one end, the other end, a point on the curve;
      // an ordinary length along the curve
      if (!state.now || state.now.page !== page || state.now.type !== "length" || !state.now.arc) {
        state.now = withDims(withColor({ page, type: "length", pts: [pt], arc: true, group: group() }));
        draw(page);
        hint();
        return;
      }
      if (e.detail > 1) return;
      state.now.pts.push(pt);
      if (state.now.pts.length >= 3) {
        const [a, b, c] = state.now.pts;
        state.now.pts = arcPoints(a, b, c);
        delete state.now.arc;
        if (pathLength(state.now.pts) < 1) { cancel(); return; }
        finish();
        return;
      }
      draw(page);
      hint();
      return;
    }
    if (SHAPES[state.tool]) {
      // Rectangle Area / Circle Area (Dec 23): one corner (the center)
      // then the opposite corner (a point on the edge); an ordinary area
      if (!state.now || state.now.page !== page || !state.now.start) {
        state.now = withDims(withColor({ page, type: "area", pts: [pt], start: pt,
                                          group: group() }));
        draw(page);
        hint();
        return;
      }
      const pts = SHAPES[state.tool](state.now.start, pt);
      delete state.now.start;
      state.now.pts = pts;
      if (Math.abs(polyArea(pts)) < 1) { cancel(); return; }
      finish();
      return;
    }
    if (!state.now || state.now.page !== page) {
      // Count Along a Run (Dec 23) is clicked out as a run
      // Count in an Area (Dec 23) is clicked out as an outline
      const t = state.tool === "along" ? "length" : state.tool === "grid" ? "area" : state.tool;
      state.now = withDims(withColor(Object.assign({ page, type: t, pts: [], group: group() },
                                                   state.tool === "along" ? { along: true } : state.tool === "grid" ? { grid: true } : {})));
    }
    if (e.detail > 1) return;            // the second click of a double
    state.now.pts.push(pt);
    if (state.tool === "calibrate" && state.now.pts.length === 2) {
      askCalibration();
      return;
    }
    draw(page);
    hint();
  }

  // Count Along a Run (Dec 23): spots along the run no more than `step`
  // apart, evenly spaced, one at each end (as app/takeoff.py points_along)
  function pointsAlong(pts, step) {
    const segs = [];
    for (let i = 1; i < pts.length; i++) segs.push(Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]));
    const total = segs.reduce((a, b) => a + b, 0);
    if (!(total > 0) || !(step > 0)) return pts.slice(0, 1);
    const n = Math.max(1, Math.ceil(total / step - 1e-9)), out = [];
    let i = 0, done = 0;
    for (let k = 0; k <= n; k++) {
      const want = total * k / n;
      while (i < segs.length - 1 && done + segs[i] < want - 1e-9) { done += segs[i]; i++; }
      const a = pts[i], b = pts[i + 1], f = segs[i] > 0 ? Math.min(1, Math.max(0, (want - done) / segs[i])) : 0;
      out.push([a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f]);
    }
    return out;
  }
  // Count in an Area (Dec 23): grid spots inside the outline, no more than
  // sx across and sy down, evenly over its box with half a space at the
  // edges (as app/takeoff.py points_in)
  function pointsIn(poly, sx, sy) {
    if (poly.length < 3 || !(sx > 0) || !(sy > 0)) return [];
    const xs = poly.map((p) => p[0]), ys = poly.map((p) => p[1]);
    const x0 = Math.min(...xs), y0 = Math.min(...ys), w = Math.max(...xs) - x0, h = Math.max(...ys) - y0;
    const nx = Math.max(1, Math.ceil(w / sx - 1e-9)), ny = Math.max(1, Math.ceil(h / sy - 1e-9));
    if (nx * ny > 200000) return new Array(nx * ny);
    const inside = (x, y) => {
      let hit = false;
      for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
        const [xi, yi] = poly[i], [xj, yj] = poly[j];
        if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) hit = !hit;
      }
      return hit;
    };
    const out = [];
    for (let r = 0; r < ny; r++) {
      const y = y0 + h * (r + 0.5) / ny;
      for (let c = 0; c < nx; c++) { const x = x0 + w * (c + 0.5) / nx; if (inside(x, y)) out.push([x, y]); }
    }
    return out;
  }
  // "8' x 10'", "10'", "1.2 m by 2.4 m" -> [across, down] dims, or null
  function spacingOf(text) {
    const parts = String(text || "").trim().split(/\s*(?:[x\u00d7*]|\bby\b)\s*/i).filter(Boolean);
    if (parts.length < 1 || parts.length > 2) return null;
    const got = parts.map(dimOf);
    if (got.some((g) => !g)) return null;
    if (got.length === 1) got.push(got[0]);
    if (!got[0].u) got[0] = { v: got[0].v, u: got[1].u };
    if (!got[1].u) got[1] = { v: got[1].v, u: got[0].u };
    return got;
  }
  function gridDone(now) {
    if (now.pts.length < 3) { draw(now.page); hint(); return; }
    const box = panel && panel.querySelector("#qsSpacing");
    const sp = spacingOf(box ? box.value : "");
    const sc = scaleFor(now.page);
    if (!sc) { draw(now.page); say("Set this page's scale first; the spacing is a real distance."); return; }
    if (!sp) { draw(now.page); say("Type the spacing (8' x 10', or 10' both ways), then click the outline again."); if (box) box.focus(); return; }
    const spots = pointsIn(now.pts, dimIn(sp[0], sc.unit) * sc.ppu, dimIn(sp[1], sc.unit) * sc.ppu);
    if (spots.length > 2000) { draw(now.page); say("That is more than 2,000 counts - check the spacing."); return; }
    if (!spots.length) { draw(now.page); say("No spot of the grid fell inside the outline."); return; }
    remember();
    for (const p of spots) state.marks.push(withColor({ page: now.page, type: "count", pts: [p], group: now.group }));
    changed();
    say(spots.length + " " + (now.group || "counts") + " in the area, at most " + dimText(sp[0]) + " x " + dimText(sp[1]) + " apart.");
  }

  // the run clicked out: count markers along it at the spacing typed
  function alongDone(now) {
    if (now.pts.length < 2) { draw(now.page); hint(); return; }
    const box = panel && panel.querySelector("#qsSpacing");
    const sp = dimOf(box ? box.value : "");
    const sc = scaleFor(now.page);
    if (!sc) { draw(now.page); say("Set this page's scale first; the spacing is a real distance."); return; }
    if (!sp) { draw(now.page); say("Type the spacing (8', 16\" or 2.4 m), then click the run again."); if (box) box.focus(); return; }
    const spots = pointsAlong(now.pts, dimIn(sp, sc.unit) * sc.ppu);
    if (spots.length > 2000) { draw(now.page); say("That is more than 2,000 counts - check the spacing."); return; }
    remember();
    for (const p of spots) state.marks.push(withColor({ page: now.page, type: "count", pts: [p], group: now.group }));
    changed();
    say(spots.length + " " + (now.group || "counts") + " along the run, at most " + dimText(sp) + " apart.");
  }

  // Angled Rectangle (Dec 23): one side a-b, the opposite side through c
  // the angle at b between a and c, 0-180 degrees (as app/takeoff.py angle)
  function angleOf(pts) {
    const [a, b, c] = pts;
    const v1 = [a[0] - b[0], a[1] - b[1]], v2 = [c[0] - b[0], c[1] - b[1]];
    const n1 = Math.hypot(v1[0], v1[1]), n2 = Math.hypot(v2[0], v2[1]);
    if (!n1 || !n2) return 0;
    return Math.acos(Math.max(-1, Math.min(1, (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2)))) * 180 / Math.PI;
  }

  // (as app/takeoff.py rect3_points)
  function rect3Points(a, b, c) {
    const dx = b[0] - a[0], dy = b[1] - a[1], L = Math.hypot(dx, dy);
    if (!(L > 0)) return [a, a, a, a];
    const nx = -dy / L, ny = dx / L, d = (c[0] - b[0]) * nx + (c[1] - b[1]) * ny;
    return [[a[0], a[1]], [b[0], b[1]], [b[0] + nx * d, b[1] + ny * d], [a[0] + nx * d, a[1] + ny * d]];
  }

  // Arc Length (Dec 23): the arc from a to b through c, as a run of points
  // (48 pieces, as the desktop's app/takeoff.py arc_points)
  function arcPoints(a, b, c, steps) {
    steps = steps || 48;
    const [ax, ay] = a, [bx, by] = b, [cx, cy] = c;
    const d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by));
    const span = Math.hypot(bx - ax, by - ay);
    if (!span || Math.abs(d) < 1e-9 * Math.max(1, span) ** 2) return [[ax, ay], [bx, by]];
    const a2 = ax * ax + ay * ay, b2 = bx * bx + by * by, c2 = cx * cx + cy * cy;
    const ox = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d;
    const oy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d;
    const r = Math.hypot(ax - ox, ay - oy), tau = 2 * Math.PI;
    const ta = Math.atan2(ay - oy, ax - ox), tb = Math.atan2(by - oy, bx - ox), tc = Math.atan2(cy - oy, cx - ox);
    const ccw = (t0, t1) => ((t1 - t0) % tau + tau) % tau;
    const sweep = ccw(ta, tc) <= ccw(ta, tb) ? ccw(ta, tb) : ccw(ta, tb) - tau;
    const out = [];
    for (let i = 0; i <= steps; i++) out.push([ox + r * Math.cos(ta + sweep * i / steps), oy + r * Math.sin(ta + sweep * i / steps)]);
    return out;
  }

  // Rectangle Area and Circle Area (Dec 23): the outline from two points
  const CIRCLE_SIDES = 72;               // as the desktop's: 0.13 % under a true circle
  const SHAPES = {
    rect: (a, b) => [[a[0], a[1]], [b[0], a[1]], [b[0], b[1]], [a[0], b[1]]],
    circle: (c, e) => {
      const r = Math.hypot(e[0] - c[0], e[1] - c[1]), out = [];
      for (let i = 0; i < CIRCLE_SIDES; i++) {
        const t = 2 * Math.PI * i / CIRCLE_SIDES;
        out.push([c[0] + r * Math.cos(t), c[1] + r * Math.sin(t)]);
      }
      return out;
    }
  };
  function polyArea(pts) {
    let s = 0;
    for (let i = 0; i < pts.length; i++) {
      const a = pts[i], b = pts[(i + 1) % pts.length];
      s += a[0] * b[1] - b[0] * a[1];
    }
    return s / 2;
  }

  // Wall height / Depth typed in the panel go on what is clicked out
  function withDims(m) {
    const h = panel && panel.querySelector("#qsHeight"), d = panel && panel.querySelector("#qsDepth");
    const dh = h ? dimOf(h.value) : null, dd = d ? dimOf(d.value) : null;
    if (m.type === "length" && dh) m.h = dh;
    if (m.type === "area" && dd) m.d = dd;
    const rv = panel && panel.querySelector("#qsRise");
    const dr = rv ? dimOf(rv.value) : null;
    if (m.type === "length" && dr) m.r = dr;
    // Openings: square feet (or the sheet's square unit) off each wall run
    const ov = panel && panel.querySelector("#qsOpen");
    const su = scaleFor(m.page) ? scaleFor(m.page).unit : "";
    const on = ov ? openingsOf(ov.value, su) : 0;
    if (m.type === "length" && dh && on > 0) { m.o = +on.toFixed(4); m.ou = su; }
    const pv = panel && panel.querySelector("#qsPitch");
    const pp = pv ? pitchOf(pv.value) : null;
    if (m.type === "area" && pp) m.p = pp;
    return m;
  }

  // the Tool Chest tool in use gives its colour to what is clicked out
  // with it, while the name box still holds its name
  function withColor(m) {
    if (state.color && okColor(state.color.color) &&
        m.group === state.color.group && m.type !== "calibrate") {
      m.color = state.color.color.slice();
    }
    return m;
  }

  // Erase lights up what a click would take (Dec 16, chief): the mark's
  // own drawing gets a red glow; nothing is redrawn for it
  function eraseHover(e, page, svg) {
    const i = state.tool === "erase" ? clickedMark(e, page, toPdf(page, svg, e)) : -1;
    for (const g of document.querySelectorAll("svg.qsTakeoff g.qsEraseHit")) {
      if (Number(g.getAttribute("data-mark")) !== i) g.classList.remove("qsEraseHit");
    }
    if (i < 0) return;
    if (!document.getElementById("qsEraseCss")) {
      const st = document.createElement("style");
      st.id = "qsEraseCss";
      st.textContent = "svg.qsTakeoff g.qsEraseHit{filter:drop-shadow(0 0 2px #e00) drop-shadow(0 0 3px #e00);" +
        "opacity:.75}svg.qsTakeoff g.qsEraseHit *{stroke:#e00}";
      document.head.appendChild(st);
    }
    const g = svg.querySelector("g[data-mark='" + i + "']");
    if (g) g.classList.add("qsEraseHit");
  }

  function onMove(e, page, svg) {
    if (state.tool === "erase") { eraseHover(e, page, svg); return; }
    if (!state.tool || state.tool === "apply") return;
    if (state.tool === "move") {
      const d = state.drag;
      if (!d || d.page !== page) return;
      // snapped to the drawing, but not to the corner being dragged
      const m = state.marks[d.mark];
      const held = m.pts[d.corner];
      m.pts[d.corner] = [1e9, 1e9];
      const to = snap(page, toPdf(page, svg, e));
      m.pts[d.corner] = held;
      m.pts[d.corner] = to;
      delete m.rv;                     // re-measured (Dec 22)
      draw(page);
      showPanel();
      return;
    }
    const pt = aim(page, toPdf(page, svg, e), e);
    state.at = { page, pt };             // where a click would land
    if (!state.now || state.now.page !== page) {
      draw(page);
      return;
    }
    if (SHAPES[state.tool] && state.now.start) {
      // the box or circle follows the pointer until the second click
      state.now.pts = SHAPES[state.tool](state.now.start, pt);
      if (state.now.pts.length < 3 || Math.abs(polyArea(state.now.pts)) < 1) state.now.pts = [state.now.start];
      state.hover = null;
      draw(page);
      return;
    }
    state.hover = { page, pt };
    draw(page);
  }

  // Multi-Item Takeoff: the "Also as" names, [{group, type}] for a shape
  // drawn as `type` ("Ceiling" is measured as what's drawn, "Base: length"
  // as a length - an area's perimeter)
  function alsoItems(type, text) {
    const out = [];
    for (const raw of String(text || "").split(/[,;\n]/)) {
      let name = raw.trim(), kind = type;
      const m = name.match(/^(.*?)\s*:\s*(area|sf|length|lf|perimeter)\s*$/i);
      if (m) {
        name = m[1].trim();
        kind = /^(area|sf)$/i.test(m[2]) ? "area" : "length";
      }
      if (name) out.push({ group: name.slice(0, 60), type: kind });
    }
    return out;
  }

  function alsoMarks(now) {
    if (now.type !== "area" && now.type !== "length") return [];
    const box = panel && panel.querySelector("#qsAlso");
    const out = [], left = [];
    for (const it of alsoItems(now.type, box ? box.value : "")) {
      if (it.group === now.group && it.type === now.type) continue;
      if (now.type === "length" && it.type === "area") {
        left.push(it.group);
        continue;
      }
      const pts = now.pts.map((p) => [p[0], p[1]]);
      if (now.type === "area" && it.type === "length") pts.push(pts[0].slice());
      out.push({ page: now.page, type: it.type, pts, group: it.group,
                 batch: now.batch });
    }
    if (left.length) {
      say("A run has no area: " + left.join(", ") + " left out. Draw an " +
          "area to take those off too.");
    }
    return out;
  }

  function finish() {
    const now = state.now;
    state.now = null;
    state.hover = null;
    if (!now) return;
    delete now.start;                    // Rectangle / Circle Area's first point
    if (now.type === "tarea" || now.type === "region" || now.arc || now.rect3) { draw(now.page); hint(); return; }
    if (now.along) { alongDone(now); return; }
    if (now.grid) { gridDone(now); return; }
    const need = now.type === "area" || now.type === "cutout" || now.type === "angle" ? 3 : 2;
    if (now.type !== "calibrate" && now.pts.length >= need) {
      now.batch = Date.now() + ":" + Math.random();
      const also = alsoMarks(now);
      if (!also.length) delete now.batch;
      remember();
      state.marks.push(now, ...also);
      changed();
    } else {
      draw(now.page);
    }
    hint();
    if (now.type !== "calibrate" && now.pts.length >= need &&
        !scaleFor(now.page)) {
      say("This page has no scale yet. Set it (above), or QuantiSheet " +
          "will use the drawing's own scale if it has one and leave " +
          "this measurement out if it doesn't.");
    }
  }

  // Esc as in other takeoff programs (Dec 16, a buyer's test: Esc threw away the run
  // being clicked out): the first Esc finishes the length or area with
  // the points placed so far, as Enter does (too few points to make one
  // are dropped); an Esc with nothing underway puts the tool down.
  // Setting the scale is not a measurement: Esc there still cancels.
  function escape() {
    const now = state.now;
    if (now && now.pts.length && now.type !== "calibrate") {
      finish();
      return "finished";
    }
    if (now && now.pts.length) {
      cancel();
      return "cancelled";
    }
    if (state.tool) {
      setTool(state.tool);               // the same tool again puts it down
      return "tool off";
    }
    return "";
  }

  function cancel() {
    const page = state.now && state.now.page;
    state.now = null;
    state.hover = null;
    if (page !== null && page !== undefined) draw(page);
    hint();
  }

  function changed() {
    stampScales();
    keep();
    drawAll();
  }

  // Copy As (Dec 10): the measurement clicked, again as the other kind
  // (an area's outline as a length, a closed run as an area) or as an
  // offset copy a set distance outside, inside or beside it
  function showCopy() {
    const box = panel && panel.querySelector("#qsCopy");
    if (!box) return;
    const m = state.tool === "copy" && state.pick >= 0 ? state.marks[state.pick] : null;
    box.hidden = !m;
    if (!m) return;
    const mi = box.querySelector("#qsMult");
    if (mi && document.activeElement !== mi) mi.value = String(markMult(m));
    const area = m.type === "area", count = m.type === "count";
    // a count is only copied several times (Copy Several Times, Dec 23)
    box.querySelector("#qsOffRow").hidden = count;
    box.querySelector("#qsAddMore").hidden = !count;
    const as = box.querySelector("#qsCopyAs");
    as.textContent = area ? "Outline as a Length" : "As an Area";
    as.title = area ? "With a Wall height typed, the outline is wall area (a room's walls)"
      : "With a Depth or Roof pitch typed, a volume or a roof area";
    as.hidden = count || (!area && m.pts.length < 3);
    // Convert (Dec 23, as the desktop's Convert Selected To): the same,
    // in place of the first one
    const cv = box.querySelector("#qsConvert");
    cv.textContent = area ? "Convert to a Length" : "Convert to an Area";
    cv.title = "Turn this measurement into " + (area ? "a length round its outline" : "an area inside it") + "; Undo turns it back";
    cv.hidden = as.hidden;
    const side = box.querySelector("#qsCopySide");
    const want = area ? ["Outside", "Inside"] : ["Left", "Right"];
    if (side.options.length !== 2 || side.options[0].value !== want[0]) {
      side.innerHTML = "";
      for (const w of want) {
        const o = document.createElement("option");
        o.value = o.textContent = w;
        side.appendChild(o);
      }
    }
    box.querySelector("#qsCopyWhat").textContent = count ? (m.group || "(no name)") + ", count. Copy it several times, a set distance apart." :
      (m.group || "(no name)") + (area ? ", area" : ", length") +
      ". The copy takes the name typed above, or keeps this one" +
      (area ? "; with a Wall height typed, the outline is wall area." : "; with a Depth or Roof pitch typed, it takes them.");
  }

  // a copy measures at the scale its first was taken at
  function withScale(c, m) {
    if (m.sc && m.sc.ppu > 0) c.sc = scaleCopy(m.sc);
    return c;
  }

  function copyAs(convert) {
    const m = state.marks[state.pick];
    if (!m) return;
    // an area with cut-outs keeps them: it isn't converted (as on a computer)
    if (convert && m.type === "area" && state.marks.some((c) => c.type === "cutout" && areaOf(c) === m)) {
      say("This area has cut-outs, so it stays an area. Use Outline as a Length for a copy.");
      return;
    }
    const was = state.marks.length;
    const pts = m.pts.map((p) => [p[0], p[1]]);
    const name = group() || m.group;
    if (m.type === "area") {
      pts.push([pts[0][0], pts[0][1]]);
      remember();
      // with a Wall height typed, the outline is the room's walls (Dec 22)
      state.marks.push(withDims(withScale({ page: m.page, type: "length", pts, group: name }, m)));
    } else {
      const n = pts.length;
      if (n > 3 && Math.hypot(pts[0][0] - pts[n - 1][0], pts[0][1] - pts[n - 1][1]) < 1) pts.pop();
      if (pts.length < 3) return;
      remember();
      // with a Depth or Roof pitch typed, a volume or a roof facet (Dec 22)
      state.marks.push(withDims(withScale({ page: m.page, type: "area", pts, group: name }, m)));
    }
    if (convert && state.marks.length > was) {
      const k = state.marks.indexOf(m);
      state.marks.splice(k, 1);
      state.pick = state.marks.length - 1;
    }
    changed();
    say(convert ? "Converted to " + (m.type === "area" ? "a length" : "an area") + ". Undo turns it back."
      : "Added. The first measurement is still there; Undo takes the copy off.");
  }

  function copyOffset() {
    const m = state.marks[state.pick];
    if (!m) return;
    const sc = markScale(m);
    if (!sc) { say("Set the scale first."); return; }
    const typed = parseLength(panel.querySelector("#qsCopyDist").value);
    if (!typed || !(typed.value > 0)) { say("Enter a distance, for example 2'."); return; }
    const feet = typed.value * (FEET[typed.unit || sc.unit] || 1);
    let d = feet / (FEET[sc.unit] || 1) * sc.ppu;
    const side = panel.querySelector("#qsCopySide").value;
    if (side === "Inside" || side === "Right") d = -d;
    const got = offsetPoints(m.pts, d, m.type === "area");
    if (!got) {
      say(m.type === "area" ? "This shape has no room for a copy that far " +
        "inside it. Try a smaller distance." : "This run can't be offset.");
      return;
    }
    remember();
    // an offset copy keeps the first's height, depth, rise, openings and pitch
    const c = withScale({ page: m.page, type: m.type, pts: got, group: group() || m.group }, m);
    for (const k of ["h", "d", "r", "o", "ou", "p"]) if (m[k] != null) c[k] = typeof m[k] === "object" ? Object.assign({}, m[k]) : m[k];
    state.marks.push(c);
    changed();
    say("Offset copy added " + side.toLowerCase() + ". Undo takes it off.");
  }

  // Copy Several Times (Dec 23, as the desktop's Copy Several Times): the
  // measurement picked, copied n times a set real distance apart toward
  // Right / Down / Left / Up as seen on screen; one Undo takes them all
  function copySeveral() {
    const m = state.marks[state.pick];
    if (!m) return;
    const sc = markScale(m);
    if (!sc) { say("Set the scale first."); return; }
    const n = Math.round(Number(panel.querySelector("#qsRepN").value));
    if (!(n >= 1 && n <= 500)) { say("Copies: 1 to 500."); return; }
    const gap = dimOf(panel.querySelector("#qsRepGap").value);
    if (!gap) { say("Enter a spacing, for example 10'."); return; }
    const d = dimIn(gap, sc.unit) * sc.ppu;               // page points
    const dir = panel.querySelector("#qsRepDir").value;
    const u = { Right: [1, 0], Down: [0, 1], Left: [-1, 0], Up: [0, -1] }[dir] || [1, 0];
    // the page direction that shows as `dir` on screen (a page may be turned)
    const vp = view(m.page).viewport, s0 = toScreen(m.page, m.pts[0]);
    const a = vp.convertToPdfPoint(s0[0], s0[1]), b = vp.convertToPdfPoint(s0[0] + u[0] * 100, s0[1] + u[1] * 100);
    const q0 = a, q1 = b;                                  // (marks are in PDF points)
    const L = Math.hypot(q1[0] - q0[0], q1[1] - q0[1]);
    if (!(L > 0)) return;
    const dx = (q1[0] - q0[0]) / L * d, dy = (q1[1] - q0[1]) / L * d;
    remember();
    for (let i = 1; i <= n; i++) {
      const c = withScale({ page: m.page, type: m.type, pts: m.pts.map((p) => [p[0] + dx * i, p[1] + dy * i]), group: m.group }, m);
      for (const k of ["h", "d", "r", "o", "ou", "p", "color"]) if (m[k] != null) c[k] = typeof m[k] === "object" ? JSON.parse(JSON.stringify(m[k])) : m[k];
      state.marks.push(c);
    }
    changed();
    say(n + " cop" + (n === 1 ? "y" : "ies") + " of " + (m.group || "the measurement") + " added, " + dimText(gap) + " apart " + dir.toLowerCase() + ". Undo takes them off.");
  }

  // Add More to This Count (Dec 23, as the desktop's): the Count tool goes
  // on under the picked count's name and colour, numbering after it
  function addMore() {
    const m = state.marks[state.pick];
    if (!m || m.type !== "count") return;
    const g = panel.querySelector("#qsGroup");
    if (g) g.value = m.group || "";
    if (okColor(m.color)) state.color = { group: m.group || "", color: m.color.slice() };
    if (state.tool !== "count") setTool("count");
    const n = state.marks.filter((x) => x.type === "count" && x.page === m.page && (x.group || "") === (m.group || "")).length;
    say("Counting " + (m.group || "(no name)") + " again: tap each one. The next is number " + (n + 1) + ".");
  }

  // the tool that draws more of a totals line's kind
  const TOOL_OF = { count: "count", length: "length", "wall area": "length", area: "area", volume: "area",
                    "roof area": "area", cutout: "cutout", radius: "radius", diameter: "diameter" };
  function ofKind(m, type) { return m.type === (TOOL_OF[type] || type); }
  const goNext = {};
  function goToGroup(g, type) {
    const hit = state.marks.map((m) => [m]).filter(([m]) => (m.group || "") === g && ofKind(m, type));
    if (!hit.length) return 0;
    const key = g + "|" + type, k = (goNext[key] || 0) % hit.length;
    goNext[key] = k + 1;
    const [m] = hit[k];
    const xs = m.pts.map((p) => p[0]), ys = m.pts.map((p) => p[1]);
    const x = Math.min(...xs) - 36, y = Math.max(...ys) + 36;
    try {
      app.pdfViewer.scrollPageIntoView({ pageNumber: m.page + 1,
                                          destArray: [null, { name: "XYZ" }, x, y, null] });
    } catch (e) { app.page = m.page + 1; }
    say((g || "(no name)") + ": " + (k + 1) + " of " + hit.length + ", page " + (m.page + 1) + ". Go to again for the next.");
    return k + 1;
  }
  function takeOffMore(g, type) {
    const tool = TOOL_OF[type];
    if (!tool) return;
    const box = panel.querySelector("#qsGroup");
    if (box) box.value = g;
    const m = state.marks.find((x) => (x.group || "") === g && okColor(x.color));
    state.color = m ? { group: g, color: m.color.slice() } : (state.color && state.color.group === g ? state.color : null);
    if (state.tool !== tool) setTool(tool);
    say("Taking off " + (g || "(no name)") + ": " + (tool === "count" ? "tap each one." : "draw it as before."));
  }

  function setTool(tool) {
    finish();
    state.tool = state.tool === tool ? null : tool;
    if (state.tool !== "calibrate") state.calY = false;
    state.pick = -1;
    showCopy();
    state.at = null;
    // a PDF editing tool (text, drawing...) steps aside for takeoff
    if (state.tool && app.pdfViewer && app.pdfViewer.annotationEditorMode > 0) {
      app.eventBus.dispatch("switchannotationeditormode",
                            { source: window, mode: 0 });
    }
    if (state.tool) loadSnaps((app.page || 1) - 1);
    const al = panel && panel.querySelector("#qsAlongRow");
    if (al) {
      al.hidden = state.tool !== "along" && state.tool !== "grid";
      const sb = panel.querySelector("#qsSpacing");
      // one box for both: a run's spacing (8') or a grid's (8' x 10')
      // (a single size is a grid's spacing both ways; a run takes one size)
      if (sb && state.tool === "along" && /x|\u00d7|by/i.test(sb.value)) sb.value = "8'";
    }
    const ar = panel && panel.querySelector("#qsAreaRow");
    if (ar) {
      ar.hidden = state.tool !== "tarea";
      const box = panel.querySelector("#qsAreaName");
      if (!ar.hidden && box && !box.value) {
        const last = state.areas.length ? state.areas[state.areas.length - 1].name : "";
        box.value = last;
        box.focus();
      }
    }
    drawAll();
    hint();
  }

  // ---- scale ------------------------------------------------------------
  // A new scale where measurements were taken at another: they keep
  // their own unless the person says Rescale (Dec 16, the buyer's test;
  // other takeoff programs ask too). Undo takes the change back either way.
  function setScale(page, sc, every, how) {
    const hit = state.marks.filter((m) => m.type !== "count" && (every || m.page === page) &&
      m.sc && m.sc.ppu > 0 && !sameScale(m.sc, sc));
    if (hit.length && !how && panel) {
      askRescale(page, sc, every, hit);
      return "asked";
    }
    remember();
    if (every) {
      state.everyPage = sc;
      state.scales = {};
    } else {
      state.scales[page] = sc;
    }
    if (how === "rescale") for (const m of hit) m.sc = scaleCopy(sc);
    changed();
    return how || "set";
  }

  // A separate vertical scale (a profile or section drawn stretched, 1" = 40'
  // across and 1" = 4' up), as on a computer (Dec 22): `ppuY` points to the
  // sheet's unit up the page; null puts it back to one scale. The page's
  // own scale stays the horizontal one. "y_axis" is the page axis that runs
  // up the screen: "x" on a page turned a quarter.
  function setVertical(page, ppuY, every) {
    const base = every ? state.everyPage : scaleFor(page);
    if (!base) return "no scale";
    const sc = { ppu: base.ppu, unit: base.unit, name: String(base.name || "").replace(/ \u00b7 vertical .*$/, "") };
    if (ppuY > 0 && Math.abs(ppuY - base.ppu) > 1e-6 * base.ppu) {
      sc.ppu_y = ppuY;
      let turn = 0;
      try { turn = ((view(page).viewport.rotation || 0) % 180 + 180) % 180; } catch (e) { turn = 0; }
      sc.y_axis = turn === 90 ? "x" : "y";
    }
    return setScale(page, sc, every);
  }
  // a preset or two clicked points in another unit, in the sheet's unit
  function ppuIn(ppu, from, to) {
    return from === to || !METRES[from] || !METRES[to] ? ppu : ppu * METRES[to] / METRES[from];
  }

  function hideRescale() {
    const box = panel && panel.querySelector("#qsRescale");
    if (box) box.hidden = true;
  }

  function askRescale(page, sc, every, hit) {
    const box = panel.querySelector("#qsRescale");
    const was = hit[0].sc;
    const n = hit.length;
    box.querySelector("#qsRescaleWhat").textContent = n + " measurement" + (n === 1 ? "" : "s") +
      (every ? " in this file" : " on this page") + " " + (n === 1 ? "was" : "were") +
      " taken at " + (was.name || was.ppu.toFixed(2) + " points to the " + was.unit) +
      ". Rescale " + (n === 1 ? "it" : "them") + " to " + (sc.name || "the new scale") +
      ", or keep " + (n === 1 ? "its" : "their") + " own scale? (Undo takes it back.)";
    box.hidden = false;
    const go = (how) => {
      box.hidden = true;
      setScale(page, sc, every, how);
      say(how === "rescale" ? "Rescaled to the new scale. Undo puts them back."
        : "New scale set; the measurements already taken keep theirs. Undo takes it back.");
    };
    box.querySelector("#qsRescaleYes").onclick = () => go("rescale");
    box.querySelector("#qsRescaleKeep").onclick = () => go("keep");
    box.scrollIntoView && box.scrollIntoView({ block: "nearest" });
  }

  function askCalibration() {
    const now = state.now;
    const box = panel.querySelector("#qsCal");
    box.hidden = false;
    panel.querySelector("#qsCalLen").focus();
    panel.querySelector("#qsCalLen").onkeydown = (e) => {
      if (e.key === "Enter") panel.querySelector("#qsCalOk").click();
    };
    panel.querySelector("#qsCalOk").onclick = () => {
      const typed = parseLength(panel.querySelector("#qsCalLen").value);
      const real = typed ? typed.value : 0;
      const unit = (typed && typed.unit) ||
        panel.querySelector("#qsCalUnit").value;
      const vert = !!state.calY;
      let dist = pathLength(now.pts);
      if (vert) {           // only the run up the page counts
        let side = false;
        try { side = ((view(now.page).viewport.rotation || 0) % 180 + 180) % 180 === 90; } catch (e) { side = false; }
        dist = Math.abs(side ? now.pts[1][0] - now.pts[0][0] : now.pts[1][1] - now.pts[0][1]);
      }
      if (!(real > 0) || !(dist > 0) || !UNITS.includes(unit)) {
        say("Type the real length of the line you clicked, for example " +
            "20 or 12' 6\".");
        return;
      }
      box.hidden = true;
      state.now = null;
      state.tool = null;
      state.calY = false;
      if (vert) {
        const base = panel.querySelector("#qsEvery").checked ? state.everyPage : scaleFor(now.page);
        if (!base) { say("Set the page's scale first; the vertical scale goes with it."); return; }
        setVertical(now.page, ppuIn(dist / real, unit, base.unit), panel.querySelector("#qsEvery").checked);
        say("Vertical scale set from the two points.");
        return;
      }
      setScale(now.page, { ppu: dist / real, unit,
                           name: Number(real.toFixed(4)) + " " + unit +
                             " by two points" },
               panel.querySelector("#qsEvery").checked);
      say("Scale set from the two points.");
    };
  }

  // ---- the panel --------------------------------------------------------
  function say(text) {
    const n = panel && panel.querySelector("#qsHint");
    if (n) n.textContent = text;
  }

  function hint() {
    const t = state.tool;
    say(t === "length" ? "Click along the run. Double-click, Enter, Esc or " +
      "Done to finish; Esc again puts the tool down. Hold Shift for a " +
      "straight or 45-degree line."
      : t === "area" ? "Click each corner. Double-click, Enter, Esc or Done " +
        "to finish; Esc again puts the tool down. Hold Shift to square up."
        : t === "rect" ? "Click one corner of the room or slab, then the opposite corner."
        : t === "circle" ? "Click the center of the round area, then a point on its edge."
        : t === "grid" ? "Type the spacing (8' x 10', or 10' both ways), then click around the room or slab. Double-click, Enter or Done to finish: counts go on a grid inside it, evenly, no more than the spacing apart."
        : t === "along" ? "Type the spacing, then click along the run (a fence, a wall, a row of lights). Double-click, Enter or Done to finish: counts go on evenly, no more than the spacing apart, one at each end."
        : t === "radius" ? (state.now && state.now.type === "radius" ? "Now click the edge." : "Click the center of the circle, then a point on its edge.")
        : t === "diameter" ? (state.now && state.now.type === "diameter" ? "Now click the other side." : "Click one side of the circle, then straight across.")
        : t === "angle" ? (state.now && state.now.type === "angle" && state.now.pts.length === 2 ? "Now click the other end."
          : state.now && state.now.type === "angle" ? "Now click the corner." : "Click one end, the corner, then the other end. The angle shows on the drawing.")
        : t === "rect3" ? (state.now && state.now.rect3 && state.now.pts.length === 2 ? "Now click a point on the opposite side."
          : state.now && state.now.rect3 ? "Click the other corner along the same side." : "Click two corners along one side of the building or room, then a point on the opposite side. For anything drawn at an angle.")
        : t === "arc" ? (state.now && state.now.arc && state.now.pts.length === 2 ? "Now click a point on the curve."
          : state.now && state.now.arc ? "Click the other end of the curve." : "Click one end of the curve (a curved wall, curb or pipe), then the other end, then a point on the curve.")
        : t === "region" ? "Pick the detail's scale, then click one corner of the detail and the opposite corner. What you measure inside it uses that scale; the page's own scale stays."
        : t === "tarea" ? "Type the area's name (Level 2, Building A, Phase 1), then click one corner and the opposite corner. Use the same name on other pages to add them together."
        : t === "cutout" ? "Click each corner of the opening, inside an " +
          "area you measured. Double-click, Enter or Done to finish."
        : t === "count" ? "Click each one. Click Count again when done."
          : t === "calibrate" && state.calY ? "Click the two ends of a known height up the page (only the run up the page counts)."
          : t === "calibrate" ? "Click the two ends of a known dimension."
            : t === "erase" ? "Click a measurement to remove it. Click " +
              "Erase again when done."
              : t === "copy" ? "Click a length or an area to copy it " +
                "as the other kind, or a set distance away. Click Copy As " +
                "again when done."
              : t === "move" ? "Drag a corner of a measurement to where " +
                "it should be. Click Move again when done."
              : t === "apply" ? "Tap a measurement to give it " +
                ((chest.apply && chest.apply.name) || "the tool") +
                "'s name and colour. Tap the tool again when done."
            : typeof window !== "undefined" && window.QS_WEB
              ? "Numbers here are a preview, from the scale you set. " +
                "Download them with Quantities (CSV), or Save for " +
                "QuantiSheet to finish the takeoff on a PC."
              : "Numbers here are a preview. QuantiSheet works out the " +
                "quantities when you press Open in QuantiSheet. Keys: " +
                "Shift+L length, Shift+A area, Shift+C count.");
    if (!panel) return;
    for (const b of panel.querySelectorAll("button[data-tool]")) {
      b.style.background = b.dataset.tool === t ? "#bd2322" : "";
      b.style.color = b.dataset.tool === t ? "#fff" : "";
    }
  }

  function showPanel() {
    if (!panel) return;
    const page = (app.page || 1) - 1;
    const sc = scaleFor(page);
    panel.querySelector("#qsScaleNow").textContent = sc
      ? "Page " + (page + 1) + " scale: " + sc.name +
        (sc.ppu_y > 0 && sc.ppu_y !== sc.ppu
          ? " \u00b7 vertical " + (sc.ppu_y >= sc.ppu ? +(sc.ppu_y / sc.ppu).toFixed(3) + "x" : "1/" + +(sc.ppu / sc.ppu_y).toFixed(3) + "x") : "")
      : "Page " + (page + 1) + ": no scale set";
    if (multOf(page) !== 1) panel.querySelector("#qsScaleNow").textContent += " \u00b7 typical sheet x" + multOf(page);
    const typ = panel.querySelector("#qsTyp");
    if (typ && document.activeElement !== typ) typ.value = String(multOf(page));
    suggest(page, !!sc);
    const list = panel.querySelector("#qsTotals");
    list.textContent = "";
    const rows = totals();
    if (state.only != null && !rows.some((r) => (r.group || "") === state.only)) state.only = null;
    if (state.only != null) {
      const bar = document.createElement("div");
      bar.id = "qsOnlyBar";
      bar.style.cssText = "font-weight:600;margin-bottom:4px";
      bar.textContent = "Showing only " + (state.only || "(no name)") + " ";
      const all = document.createElement("button");
      all.id = "qsShowAll";
      all.textContent = "Show All";
      all.onclick = () => { state.only = null; drawAll(); showPanel(); };
      bar.appendChild(all);
      list.appendChild(bar);
    }
    for (const r of rows) {
      const li = document.createElement("div");
      const what = r.type === "count" ? r.n + " ea"
        : r.type === "cutout" ? r.n + " " + r.unit + " (won't be taken off)"
        : r.unit.startsWith("?") ? r.n + " without a scale"
          : r.value.toFixed(2) + " " + r.unit;
      // Dec 16 (a buyer's test: a second run with the same name looked
      // dropped): runs of one name add up on one line, which says so
      const runs = r.type !== "count" && r.n > 1
        ? " (" + r.n + " " + (r.type === "area" || r.type === "volume" || r.type === "roof area" ? "areas" : "runs") + ")" : "";
      li.textContent = (r.group || "(no name)") + " - " +
        r.type + ": " + what + runs + " ";
      const g = r.group || "", on = state.only === g;
      const eye = document.createElement("button");
      eye.className = "qsOnly";
      eye.dataset.group = g;
      eye.textContent = on ? "Show All" : "Only";
      eye.title = on ? "Show every item again" : "Show only " + (g || "(no name)") + " on the drawing";
      eye.style.cssText = "font-size:11px;padding:0 6px;margin-left:2px";
      eye.onclick = () => { state.only = on ? null : g; drawAll(); showPanel(); };
      li.appendChild(eye);
      // Rename (Dec 23, as the desktop takeoff panel's Rename): every
      // measurement of this name takes the new one
      const rn = document.createElement("button");
      rn.className = "qsRename";
      rn.dataset.group = g;
      rn.textContent = "Rename";
      rn.style.cssText = eye.style.cssText;
      rn.onclick = () => renameRow(li, g);
      li.appendChild(rn);
      // Color and Delete (Dec 23, as the desktop takeoff panel's Change
      // Color and Delete): for every measurement of this name
      if (r.type !== "cutout") {
        const col = document.createElement("input");
        col.type = "color";
        col.className = "qsColor";
        col.dataset.group = g;
        col.value = hexOf(colorFor(state.marks.find((m) => (m.group || "") === g && m.type !== "cutout") || { group: g, type: r.type }));
        col.title = "Change the colour of " + (g || "(no name)");
        col.setAttribute("aria-label", col.title);
        col.style.cssText = "width:26px;height:18px;padding:0;border:0;vertical-align:middle;margin-left:2px";
        col.onchange = () => {
          const n = recolorGroup(g, col.value);
          if (n) say(n + " measurement" + (n === 1 ? "" : "s") + " of " + (g || "(no name)") + " recoloured. Undo takes it back.");
        };
        li.appendChild(col);
      }
      // Go to and Take Off (Dec 23, as the desktop takeoff panel's):
      // the next measurement of this name on the drawing; draw more of it
      const go = document.createElement("button");
      go.className = "qsGoTo";
      go.dataset.group = g;
      go.textContent = "Go to";
      go.title = "Show the next " + (g || "(no name)") + " on the drawing";
      go.style.cssText = eye.style.cssText;
      go.onclick = () => goToGroup(g, r.type);
      li.appendChild(go);
      const tk = document.createElement("button");
      tk.className = "qsTakeOff";
      tk.dataset.group = g;
      tk.textContent = "Take Off";
      tk.title = "Draw more " + (g || "(no name)");
      tk.style.cssText = eye.style.cssText;
      tk.onclick = () => takeOffMore(g, r.type);
      li.appendChild(tk);
      const del = document.createElement("button");
      del.className = "qsDelete";
      del.dataset.group = g;
      del.textContent = "Delete";
      del.style.cssText = eye.style.cssText;
      del.onclick = () => deleteRow(li, g);
      li.appendChild(del);
      list.appendChild(li);
    }
    const typical = Object.entries(state.pageMult).sort((a, b) => a[0] - b[0]);
    if (state.marks.length && typical.length) {
      const li = document.createElement("div");
      li.style.color = "#4d5f5c";
      li.textContent = "Typical sheets: " + typical.map(([k, n]) => "page " + (Number(k) + 1) + " x" + n).join(", ");
      list.appendChild(li);
    }
    const rev = state.marks.filter((m) => m.rv);
    if (rev.length) {
      const li = document.createElement("div");
      li.id = "qsRevised";
      li.style.cssText = "color:#8a4b00;font-weight:600;margin-top:4px";
      const where = [...new Set(rev.map((m) => (m.group || "(no name)") + " on page " + (m.page + 1)))].slice(0, 4).join(", ");
      li.textContent = "Check - drawing revised: " + rev.length + " measurement(s) (" + where + (rev.length > 4 ? "..." : "") +
        "). Move a corner to re-measure one, or ";
      const b = document.createElement("button");
      b.textContent = "Mark All Checked";
      b.id = "qsRevisedOk";
      b.onclick = () => { clearRevised(); };
      li.appendChild(b);
      list.appendChild(li);
    }
    if (!state.marks.length) list.textContent = "Nothing measured yet.";
    if (state.areas.length) areasPanel(list);
  }

  function renameRow(li, g) {
    li.textContent = "";
    const box = document.createElement("input");
    box.id = "qsRenameBox";
    box.value = g;
    box.maxLength = 60;
    box.setAttribute("aria-label", "New name for " + (g || "(no name)"));
    const ok = document.createElement("button"), no = document.createElement("button");
    ok.id = "qsRenameOk"; ok.textContent = "OK";
    no.textContent = "Cancel";
    const go = () => {
      const n = renameGroup(g, box.value);
      if (n) say(n + " measurement" + (n === 1 ? "" : "s") + " renamed " + box.value.trim() + ". Undo takes it back.");
      else showPanel();
    };
    ok.onclick = go;
    no.onclick = () => showPanel();
    box.addEventListener("keydown", (e) => { if (e.key === "Enter") go(); if (e.key === "Escape") showPanel(); });
    li.append(box, " ", ok, " ", no);
    box.focus();
    box.select();
  }
  function renameGroup(from, to) {
    to = String(to || "").trim().slice(0, 60);
    if (!to || to === from) return 0;
    const hit = state.marks.filter((m) => (m.group || "") === from);
    if (!hit.length) return 0;
    remember();
    for (const m of hit) m.group = to;
    if (state.color && state.color.group === from) state.color.group = to;
    if (state.only === from) state.only = to;
    changed();
    return hit.length;
  }

  function hexOf(css) {
    if (/^#[0-9a-f]{6}$/i.test(css)) return css.toLowerCase();
    const n = String(css).match(/\d+/g) || [0, 0, 0];
    return "#" + n.slice(0, 3).map((v) => Math.max(0, Math.min(255, +v)).toString(16).padStart(2, "0")).join("");
  }
  function recolorGroup(g, hex) {
    const c = [1, 3, 5].map((i) => parseInt(String(hex).slice(i, i + 2), 16) / 255);
    if (!okColor(c)) return 0;
    const hit = state.marks.filter((m) => (m.group || "") === g && m.type !== "cutout" && m.type !== "calibrate");
    if (!hit.length) return 0;
    remember();
    for (const m of hit) m.color = c.slice();
    state.color = { group: g, color: c.slice() };
    changed();
    return hit.length;
  }
  function deleteRow(li, g) {
    const n = state.marks.filter((m) => (m.group || "") === g).length;
    li.textContent = "Delete all " + n + " measurement" + (n === 1 ? "" : "s") + " of " + (g || "(no name)") + "? ";
    const yes = document.createElement("button"), no = document.createElement("button");
    yes.id = "qsDeleteOk"; yes.textContent = "Delete";
    no.textContent = "Cancel";
    yes.onclick = () => {
      const k = deleteGroup(g);
      if (k) say(k + " measurement" + (k === 1 ? "" : "s") + " of " + (g || "(no name)") + " deleted. Undo brings them back.");
      else showPanel();
    };
    no.onclick = () => showPanel();
    li.append(yes, " ", no);
  }
  function deleteGroup(g) {
    const keep = state.marks.filter((m) => (m.group || "") !== g);
    const k = state.marks.length - keep.length;
    if (!k) return 0;
    remember();
    state.marks = keep;
    state.pick = -1;
    if (state.only === g) state.only = null;
    changed();
    return k;
  }

  // the totals split by Takeoff Area, under the totals (Dec 23)
  function areasPanel(list) {
    const box = document.createElement("div");
    box.id = "qsByArea";
    box.style.cssText = "margin-top:6px;border-top:1px solid #e0e6e5;padding-top:4px";
    const { cols, lines } = byArea();
    const head = document.createElement("div");
    head.innerHTML = "<b>By Takeoff Area</b> ";
    const dl = document.createElement("button");
    dl.id = "qsAreasCsv";
    dl.textContent = "Quantities by Area (CSV)";
    dl.onclick = () => {
      if (!lines.length) { say("Nothing measured yet."); return; }
      const url = URL.createObjectURL(new Blob([areasCsv()], { type: "text/csv" }));
      const a = document.createElement("a");
      const nm = (window.QSWeb && window.QSWeb.name ? window.QSWeb.name() : "takeoff").replace(/\.pdf$/i, "");
      a.href = url; a.download = nm + " - quantities by area.csv";
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
    };
    head.appendChild(dl);
    box.appendChild(head);
    if (!lines.length) {
      const d = document.createElement("div");
      d.textContent = state.areas.length + " Takeoff Area(s); nothing measured in them yet.";
      box.appendChild(d);
    }
    for (const c of cols) {
      const d = document.createElement("div");
      d.className = "qsAreaLine";
      const parts = lines.filter((ln) => c in ln.by).map((ln) => (ln.group || "(no name)") + " " +
        (ln.type === "count" ? Math.round(ln.by[c]) + " ea" : ln.by[c].toFixed(2) + " " + ln.unit));
      d.innerHTML = "<span style='color:#1c59d9;font-weight:600'></span>: ";
      d.firstChild.textContent = c;
      d.appendChild(document.createTextNode(parts.join(", ")));
      box.appendChild(d);
    }
    list.appendChild(box);
  }

  // Slip Sheet's "Check - drawing revised" (Dec 22): which measurements a
  // revision ran through, set by the engine on the saved job; cleared by
  // re-measuring (a corner moved) or here
  function clearRevised() {
    let n = 0;
    for (const m of state.marks) if (m.rv) { delete m.rv; n++; }
    if (n) { keep(); if (app && app.pdfViewer) drawAll(); showPanel(); }
    return n;
  }

  // What the page's own words say its scale is, offered as a button.
  const said = new Map();              // page -> scale or null

  function suggest(page, has) {
    const box = panel.querySelector("#qsSaid");
    const show = (sc) => {
      if ((app.page || 1) - 1 !== page) return;
      box.hidden = !sc || has;
      if (box.hidden) return;
      box.querySelector("span").textContent = "This page says " + sc.name +
        ". ";
      box.querySelector("button").onclick = () => {
        setScale(page, sc, panel.querySelector("#qsEvery").checked);
        say("Scale set: " + sc.name + ". Check it against a dimension.");
      };
    };
    if (has || !app.pdfDocument) {
      box.hidden = true;
      return;
    }
    if (said.has(page)) {
      show(said.get(page));
      return;
    }
    box.hidden = true;
    app.pdfDocument.getPage(page + 1).then((p) => p.getTextContent())
      .then((tc) => {
        const sc = scaleInText(tc.items.map((i) => i.str).join(" "));
        said.set(page, sc);
        show(sc);
      }).catch(() => said.set(page, null));
  }

  const DOCK = 300;

  // Show or hide the takeoff column; the page area gives it the room. On
  // a narrow screen (a phone) it is a strip along the bottom instead.
  function narrow() {
    return typeof window !== "undefined" && window.innerWidth < 700;
  }

  function dock(show) {
    panel.hidden = !show;
    const area = document.getElementById("viewerContainer");
    const low = narrow();
    panel.classList.toggle("qsLow", low);
    panel.style.top = low ? "auto" : "32px";
    panel.style.width = low ? "100%" : DOCK + "px";
    panel.style.height = low ? "42vh" : "";
    panel.style.borderLeft = low ? "0" : "1px solid #b8c4c2";
    panel.style.borderTop = low ? "1px solid #b8c4c2" : "0";
    if (area) {
      area.style.right = show && !low ? DOCK + "px" : "";
      area.style.bottom = show && low ? "42vh" : "";
    }
    window.dispatchEvent(new Event("resize"));
  }

  function build() {
    panel = document.createElement("div");
    panel.id = "qsTakeoffPanel";
    panel.hidden = true;
    // a column of its own down the right side: the drawing is never
    // covered (Nov 28: floating, it sat on top of what was being measured)
    panel.style.cssText = "position:fixed;right:0;top:32px;bottom:0;" +
      "z-index:100000;width:" + DOCK + "px;box-sizing:border-box;" +
      "padding:10px 12px;overflow:auto;background:#fff;color:#1d2b29;" +
      "font:13px system-ui,sans-serif;border-left:1px solid #b8c4c2";
    const btn = "padding:5px 9px;margin:2px 3px 2px 0;border:1px solid " +
      "#9fb1ae;border-radius:5px;background:#f3f6f5;cursor:pointer;" +
      "font:600 12px system-ui,sans-serif";
    const opts = PRESETS.map((p, i) => "<option value='" + i + "'></option>")
      .join("");
    panel.innerHTML =
      "<div style='font-weight:700;margin-bottom:4px'>Takeoff</div>" +
      "<div id='qsScaleNow' style='margin-bottom:4px'></div>" +
      "<div id='qsSaid' hidden style='margin-bottom:4px'><span></span>" +
      "<button style=\"" + btn + "\">Use it</button></div>" +
      "<select id='qsPreset' style='max-width:150px'>" +
      "<option value=''>Set scale...</option>" + opts + "</select> " +
      "<button data-tool='calibrate' style=\"" + btn + "\">By two points" +
      "</button>" +
      "<label style='display:block;margin:3px 0'><input type='checkbox' " +
      "id='qsEvery'> for every page</label>" +
      // a separate vertical scale, for a profile or section (Dec 22)
      "<div id='qsVertRow' style='margin:3px 0'>" +
      "<select id='qsPresetY' style='max-width:150px' title='A separate scale up the page, for a profile or section drawn stretched'>" +
      "<option value=''>Vertical scale...</option><option value='same'>Same as across</option>" + opts + "</select> " +
      "<button id='qsCalY' style=\"" + btn + "\">Vertical by two points</button></div>" +
      // a detail drawn at another scale (Dec 28): a box with its own scale
      "<div id='qsRegionRow' style='margin:3px 0' title='A detail drawn at another scale (an enlarged plan, a section): what you measure inside its box uses its scale'>" +
      "<select id='qsRegionScale' style='max-width:150px' aria-label='The detail&#39;s scale'>" + opts + "</select> " +
      "<button data-tool='region' style=\"" + btn + "\">Detail at another scale</button></div>" +
      "<div id='qsTypRow' style='margin:3px 0' title='A typical floor: everything taken off on this sheet counts this many times in the totals (5 for floors 2-6)'>" +
      "<label>Typical sheet: counts <input id='qsTyp' type='number' min='1' max='999' step='1' inputmode='numeric' style='width:4em' aria-label='How many times this sheet counts'> time(s)</label></div>" +
      "<label style='display:block;margin:3px 0'><input type='checkbox' " +
      "id='qsSnap' checked> Snap to the drawing's line ends</label>" +
      "<label style='display:block;margin:3px 0' title='Side Lengths: each side of every run and area labelled with its real length'><input type='checkbox' " +
      "id='qsSides'> Side lengths</label>" +
      "<label style='display:block;margin:3px 0'>Labels: <select id='qsCaption' aria-label='What the labels say'>" +
      "<option value='both'>Name and quantity</option><option value='value'>Quantity only</option><option value='name'>Name only</option></select></label>" +
      "<div id='qsCal' hidden style='margin:4px 0'>Real length: " +
      "<input id='qsCalLen' size='6'> <select id='qsCalUnit'></select> " +
      "<button id='qsCalOk' style=\"" + btn + "\">Set</button></div>" +
      // a new scale where measurements were taken at another (Dec 16)
      "<div id='qsRescale' hidden role='alertdialog' style='margin:4px 0;padding:6px;" +
      "border:1px solid #b5651d;border-radius:4px;background:#fff7ec'>" +
      "<div id='qsRescaleWhat' style='margin-bottom:4px'></div>" +
      "<button id='qsRescaleYes' style=\"" + btn + "\">Rescale</button> " +
      "<button id='qsRescaleKeep' style=\"" + btn + "\">Keep their scale</button></div>" +
      "<div id='qsNameRow' style='margin-top:6px'>Name: <input id='qsGroup' " +
      "size='18' maxlength='60' placeholder='Walls, Doors...'>" +
      // Multi-Item Takeoff (Dec 12): what is traced is taken off as these items too
      "<div style='margin-top:3px'>Also as: <input id='qsAlso' size='18' " +
      "maxlength='300' placeholder='Ceiling, Base: length' title='Trace " +
      "once, take off several items: names separated by commas. An area " +
      "gives a length item its perimeter.'></div>" +
      // Dec 22: wall area and volume, as the desktop's Wall Area and Volume
      "<div id='qsDims' style='margin-top:3px'><label title='A Length with a height is taken off as wall area (length x height)'>Wall height: " +
      "<input id='qsHeight' size='5' maxlength='12' placeholder=\"9'\" inputmode='decimal'></label> " +
      "<label title='Doors and windows to take off each wall run, as sizes (3x7 x2, 6x4) or an area (with a Wall height)'>Openings: " +
      "<input id='qsOpen' size='7' maxlength='60' placeholder='3x7 x2'></label> " +
      "<label title='An Area with a depth is taken off as volume (cubic yards on a sheet in feet)'>Depth: " +
      "<input id='qsDepth' size='5' maxlength='12' placeholder='4\"' inputmode='decimal'></label> " +
      "<label title='Each Length gets this vertical rise or drop added (a conduit or pipe going up or down a wall)'>Rise/drop: " +
      "<input id='qsRise' size='5' maxlength='12' placeholder=\"10'\" inputmode='decimal'></label> " +
      "<label title='An Area with a roof pitch is taken off on the slope (plan area x the slope factor), as a roof facet'>Roof pitch: " +
      "<input id='qsPitch' size='5' maxlength='10' placeholder='6/12'></label></div></div>" +
      "<div id='qsTools' style='margin-top:4px'>" +
      "<button data-tool='length' style=\"" + btn + "\">Length</button>" +
      "<button data-tool='area' style=\"" + btn + "\">Area</button>" +
      "<button data-tool='rect' title='Rectangle Area: click one corner, then the opposite corner' style=\"" + btn + "\">Rectangle</button>" +
      "<button data-tool='circle' title='Circle Area: click the center, then a point on the edge' style=\"" + btn + "\">Circle</button>" +
      "<button data-tool='rect3' title='Angled Rectangle: two corners along one side, then a point on the opposite side' style=\"" + btn + "\">Angled Rect</button>" +
      "<button data-tool='arc' title='Arc Length: click one end of the curve, the other end, then a point on the curve' style=\"" + btn + "\">Arc</button>" +
      "<button data-tool='radius' title='Radius: click the center, then a point on the edge' style=\"" + btn + "\">Radius</button>" +
      "<button data-tool='diameter' title='Diameter: click one side of the circle, then straight across' style=\"" + btn + "\">Diameter</button>" +
      "<button data-tool='angle' title='Angle: click one end, the corner, then the other end' style=\"" + btn + "\">Angle</button>" +
      "<button data-tool='along' title='Count Along a Run: click along a fence, wall or row of lights, then Done; counts go on at the spacing' style=\"" + btn + "\">Count Along</button>" +
      "<button data-tool='grid' title='Count in an Area: click around the room or slab, then Done; counts go on a grid at the spacing (8 x 10 ft)' style=\"" + btn + "\">Count in Area</button>" +
      "<button data-tool='tarea' title='Takeoff Area: a named box (Level 2, Building A, Phase 1); quantities are split by area' style=\"" + btn + "\">Takeoff Area</button>" +
      "<button data-tool='cutout' style=\"" + btn + "\">Cut-out</button>" +
      "<button data-tool='count' style=\"" + btn + "\">Count</button>" +
      "<button data-tool='move' style=\"" + btn + "\">Move</button>" +
      "<button data-tool='erase' style=\"" + btn + "\">Erase</button>" +
      "<button data-tool='copy' title='Copy a measurement as the other " +
      "kind, or a set distance outside, inside or beside it' style=\"" +
      btn + "\">Copy As</button>" +
      "<button id='qsDone' style=\"" + btn + "\">Done</button>" +
      "<button id='qsUndo' style=\"" + btn + "\">Undo</button>" +
      "<button id='qsClear' style=\"" + btn + "\">Clear</button></div>" +
      "<div id='qsAlongRow' hidden style='margin-top:4px'><label>Spacing " +
      "<input id='qsSpacing' size='10' maxlength='30' placeholder=\"8'\" value=\"8'\"></label></div>" +
      "<div id='qsAreaRow' hidden style='margin-top:4px'><label>Area name " +
      "<input id='qsAreaName' size='16' maxlength='60' placeholder='Level 2'></label></div>" +
      "<div id='qsChest' style='margin-top:6px;border-top:1px solid " +
      "#e0e6e5;padding-top:4px'>" +
      "<div style='display:flex;gap:6px;align-items:center;flex-wrap:wrap'>" +
      "<b>Tool Chest</b><select id='qsSet' style='max-width:150px'></select>" +
      "<label><input type='checkbox' id='qsApply'> Apply to tapped</label>" +
      "</div>" +
      "<input id='qsFind' size='18' placeholder='Find a tool...' " +
      "style='margin:3px 0'>" +
      "<div id='qsChestList'></div>" +
      "<div><button id='qsSaveTool' style=\"" + btn + "\">Save as tool" +
      "</button><button id='qsOpenSet' style=\"" + btn + "\">Open set " +
      "file</button><button id='qsSaveSet' style=\"" + btn + "\">Save set " +
      "file</button><button id='qsDelTool' style=\"" + btn + "\">" +
      "Remove tool</button></div>" +
      "<input type='file' id='qsSetFile' accept='.qstools,.json," +
      "application/json' hidden></div>" +
      "<div id='qsCopy' hidden style='margin-top:6px;border-top:1px solid " +
      "#e0e6e5;padding-top:4px'><div id='qsCopyWhat' style='margin-bottom:" +
      "4px'></div><button id='qsCopyAs' style=\"" + btn + "\"></button>" +
      "<button id='qsConvert' style=\"" + btn + "\"></button>" +
      "<div id='qsOffRow' style='margin-top:4px'>Offset copy: <input id='qsCopyDist' " +
      "size='6' placeholder=\"2'\" aria-label='Offset distance'> " +
      "<select id='qsCopySide' aria-label='Side'></select> " +
      "<button id='qsCopyOff' style=\"" + btn + "\">Add</button></div>" +
      // Add More to This Count (Dec 23, as the desktop's)
      "<button id='qsAddMore' hidden style=\"" + btn + "\">Add More to This Count</button>" +
      // Set Typical Count (Dec 23, as the desktop's)
      "<div style='margin-top:4px'>Typical: counts <input id='qsMult' type='number' min='1' max='1000000' step='1' inputmode='numeric' style='width:5em' aria-label='How many identical units this stands for'> time(s) " +
      "<button id='qsMultOk' style=\"" + btn + "\">Set</button></div>" +
      // Copy Several Times (Dec 23, as the desktop's)
      "<div style='margin-top:4px'>Copy several: <input id='qsRepN' type='number' min='1' max='500' value='3' inputmode='numeric' style='width:3.5em' aria-label='How many copies'> " +
      "x <input id='qsRepGap' size='6' value=\"10'\" aria-label='Spacing'> " +
      "<select id='qsRepDir' aria-label='Direction'><option>Right</option><option>Down</option><option>Left</option><option>Up</option></select> " +
      "<button id='qsRepOk' style=\"" + btn + "\">Copy</button></div></div>" +
      "<div id='qsTotals' style='margin-top:6px;" +
      "border-top:1px solid #e0e6e5;padding-top:4px'></div>" +
      "<div id='qsHint' style='margin-top:6px;color:#4d5f5c'></div>";
    document.body.appendChild(panel);
    // on a phone the tools come first in the strip, then the name, then
    // the scale and the totals (the strip is short; it scrolls)
    const css = document.createElement("style");
    css.textContent = "#qsTakeoffPanel.qsLow{display:flex;flex-direction:" +
      "column}#qsTakeoffPanel.qsLow[hidden]{display:none}" +
      "#qsTakeoffPanel.qsLow #qsTools{order:-2;margin-top:0}" +
      "#qsTakeoffPanel.qsLow #qsNameRow{order:-1;margin:2px 0 6px}" +
      "#qsTakeoffPanel.qsLow button{padding:7px 10px}" +
      "#qsTakeoffPanel.qsLow>button,#qsTakeoffPanel.qsLow>select" +
      "{align-self:flex-start}";
    document.head.appendChild(css);
    const sel = panel.querySelector("#qsPreset");
    PRESETS.forEach((p, i) => { sel.options[i + 1].textContent = p[0]; });
    const sides = panel.querySelector("#qsSides");
    try { sides.checked = localStorage.getItem("qsSides") === "1"; } catch (e) { /* private mode */ }
    sides.addEventListener("change", () => {
      try { localStorage.setItem("qsSides", sides.checked ? "1" : "0"); } catch (e) { /* private mode */ }
      drawAll();
    });
    const cap = panel.querySelector("#qsCaption");
    try { const v = localStorage.getItem("qsCaption"); if (v === "value" || v === "name") cap.value = v; } catch (e) { /* private mode */ }
    cap.addEventListener("change", () => {
      try { localStorage.setItem("qsCaption", cap.value); } catch (e) { /* private mode */ }
      drawAll();
    });
    const typ = panel.querySelector("#qsTyp");
    typ.addEventListener("change", () => {
      const page = (app.page || 1) - 1;
      const n = setPageMult(page, typ.value);
      typ.value = String(n);
      say(n === 1 ? "Page " + (page + 1) + " counts once." : "Page " + (page + 1) + "'s takeoff counts " + n + " times in the totals (a typical sheet).");
    });
    const selY = panel.querySelector("#qsPresetY");
    PRESETS.forEach((p, i) => { selY.options[i + 2].textContent = p[0]; });
    const selR = panel.querySelector("#qsRegionScale");
    PRESETS.forEach((p, i) => { selR.options[i].textContent = p[0]; });
    selR.value = "6";                                 // 1/2" = 1'-0"
    selY.addEventListener("change", () => {
      const page = (app.page || 1) - 1, every = panel.querySelector("#qsEvery").checked;
      const base = every ? state.everyPage : scaleFor(page);
      const v = selY.value;
      selY.value = "";
      if (!v) return;
      if (!base) { say("Set the page's scale first; the vertical scale goes with it."); return; }
      if (v === "same") { setVertical(page, null, every); say("One scale both ways again."); return; }
      const p = PRESETS[Number(v)];
      if (!p) return;
      setVertical(page, ppuIn(p[1], p[2], base.unit), every);
      say("Vertical scale set: " + p[0] + ".");
    });
    panel.querySelector("#qsCalY").addEventListener("click", () => {
      const page = (app.page || 1) - 1;
      if (!(panel.querySelector("#qsEvery").checked ? state.everyPage : scaleFor(page))) {
        say("Set the page's scale first; the vertical scale goes with it.");
        return;
      }
      if (state.tool !== "calibrate") setTool("calibrate");
      state.calY = true;
      hint();
    });
    const cu = panel.querySelector("#qsCalUnit");
    for (const u of UNITS) {
      const o = document.createElement("option");
      o.value = o.textContent = u;
      cu.appendChild(o);
    }
    sel.addEventListener("change", () => {
      const p = PRESETS[Number(sel.value)];
      if (sel.value === "" || !p) return;
      setScale((app.page || 1) - 1, { ppu: p[1], unit: p[2], name: p[0] },
               panel.querySelector("#qsEvery").checked);
      sel.value = "";
      say("Scale set: " + p[0] + ".");
    });
    for (const b of panel.querySelectorAll("button[data-tool]")) {
      b.addEventListener("click", () => setTool(b.dataset.tool));
    }
    buildChest(btn);
    // finishes a length or area without a double-click (a finger can't
    // double-click reliably; Enter does the same on a keyboard)
    panel.querySelector("#qsDone").addEventListener("click", () => finish());
    panel.querySelector("#qsCopyAs").addEventListener("click", () => copyAs(false));
    panel.querySelector("#qsConvert").addEventListener("click", () => copyAs(true));
    panel.querySelector("#qsCopyOff").addEventListener("click", copyOffset);
    panel.querySelector("#qsRepOk").addEventListener("click", copySeveral);
    panel.querySelector("#qsAddMore").addEventListener("click", addMore);
    panel.querySelector("#qsMultOk").addEventListener("click", () => {
      const i = state.pick, m = state.marks[i];
      if (!m) return;
      const n = setMarkMult(i, panel.querySelector("#qsMult").value);
      if (!n) { say("Type how many identical units it stands for: 1 to 1,000,000."); return; }
      say(n === 1 ? (m.group || "It") + " counts once." : (m.group || "It") + " now counts " + n + " times (a typical unit). Undo takes it back.");
    });
    panel.querySelector("#qsUndo").addEventListener("click", () => {
      if (!undo()) say("Nothing to undo.");
      else showCopy();
    });
    let sure = 0;
    panel.querySelector("#qsClear").addEventListener("click", (e) => {
      // no pop-up boxes in an add-on page: a second click confirms
      if (Date.now() - sure > 4000) {
        sure = Date.now();
        e.target.textContent = "Clear all?";
        setTimeout(() => { e.target.textContent = "Clear"; }, 4000);
        return;
      }
      remember();
      state.marks = [];
      state.now = null;
      e.target.textContent = "Clear";
      changed();
    });
    hint();
  }

  // ---- Tool Chest in the column ---------------------------------------
  let removing = false;

  function buildChest(btn) {
    loadChest();
    const g = panel.querySelector("#qsGroup");
    // typing another name: back to that name's own colour
    g.addEventListener("input", () => {
      if (state.color && g.value.trim() !== state.color.group) state.color = null;
    });
    panel.querySelector("#qsSet").addEventListener("change", (e) => {
      chest.set = e.target.value;
      renderChest();
    });
    panel.querySelector("#qsFind").addEventListener("input", (e) => {
      chest.find = e.target.value;
      renderChest();
    });
    panel.querySelector("#qsApply").addEventListener("change", (e) => {
      if (!e.target.checked && state.tool === "apply") setTool("apply");
      chest.apply = null;
      renderChest();
      say(e.target.checked ? "Apply to tapped: pick a tool, then tap the " +
          "measurements that should become it." : "");
    });
    panel.querySelector("#qsSaveTool").addEventListener("click", saveAsTool);
    panel.querySelector("#qsDelTool").addEventListener("click", () => {
      removing = !removing;
      renderChest();
      say(removing ? "Tap a tool in this set to remove it. Tap Remove " +
          "tool again when done." : "");
    });
    const file = panel.querySelector("#qsSetFile");
    panel.querySelector("#qsOpenSet").addEventListener("click", () => file.click());
    file.addEventListener("change", () => {
      const f = file.files && file.files[0];
      file.value = "";
      if (!f) return;
      if (/\.btx$/i.test(f.name)) {
        say("A .btx tool set opens in the QuantiSheet desktop " +
            "app (Tool Chest > Open a Tool Set File). Save it there as a " +
            ".qstools file to use it here.");
        return;
      }
      f.text().then((text) => {
        const got = readSets(text);
        const names = Object.keys(got.sets);
        for (const n of names) chest.sets[n] = got.sets[n];
        chest.set = names[0];
        saveChest();
        renderChest();
        say("Opened " + names.map((n) => "'" + n + "'").join(", ") +
            " (a set with the same name is replaced).");
      }).catch((e) => say(e.message || "That file can't be read."));
    });
    panel.querySelector("#qsSaveSet").addEventListener("click", () => {
      if (!chest.sets[chest.set]) return;
      const blob = new Blob([writeSets(chest.sets, [chest.set])],
                            { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = chest.set.replace(/[\\/:*?"<>|]+/g, "-") + ".qstools";
      document.body.appendChild(a);
      a.click();
      setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
      say("Saved '" + chest.set + "' as a .qstools file: open it in the " +
          "desktop app or on another phone or tablet.");
    });
    renderChest();
  }

  function chip(t, where, i) {
    const b = document.createElement("button");
    const kind = WEB_KIND[t.tool] || markKind(t);
    const c = okColor(t.color) ? "rgb(" + t.color.map((v) =>
      Math.round(v * 255)).join(",") + ")" : "#888";
    b.style.cssText = "padding:5px 9px;margin:2px 3px 2px 0;border:1px " +
      "solid #9fb1ae;border-radius:5px;background:#f3f6f5;cursor:pointer;" +
      "font:600 12px system-ui,sans-serif;display:inline-flex;gap:6px;" +
      "align-items:center";
    const dot = document.createElement("span");
    dot.style.cssText = "width:11px;height:11px;border-radius:50%;flex:none;" +
      "background:" + c;
    b.appendChild(dot);
    b.appendChild(document.createTextNode(t.name));
    b.title = kind ? t.name + " (" + kind + ")" :
      t.name + ": this kind of tool works in the desktop app";
    if (!kind && !removing) b.disabled = true, b.style.opacity = 0.45;
    const on = chest.apply && chest.apply.name === t.name &&
      chest.apply.tool === t.tool && state.tool === "apply";
    if (on) { b.style.background = "#bd2322"; b.style.color = "#fff"; }
    b.addEventListener("click", () => {
      if (removing && where === "set") {
        chest.sets[chest.set].splice(i, 1);
        if (!chest.sets[chest.set].length) delete chest.sets[chest.set];
        if (!chest.sets[chest.set]) chest.set = Object.keys(chest.sets)[0] || "";
        saveChest();
        renderChest();
        return;
      }
      useChestTool(t);
    });
    return b;
  }

  function renderChest() {
    if (!panel) return;
    const sel = panel.querySelector("#qsSet");
    const list = panel.querySelector("#qsChestList");
    if (!sel || !list) return;
    sel.textContent = "";
    for (const n of Object.keys(chest.sets)) {
      const o = document.createElement("option");
      o.value = o.textContent = n;
      sel.appendChild(o);
    }
    sel.value = chest.set;
    list.textContent = "";
    const words = chest.find.toLowerCase().split(/\s+/).filter(Boolean);
    const shown = (t) => words.every((w) =>
      (t.name + " " + (t.subject || "") + " " + (WEB_KIND[t.tool] || ""))
        .toLowerCase().includes(w));
    const rec = chest.recent.filter((t) => (WEB_KIND[t.tool] || markKind(t)) && shown(t));
    if (rec.length && !removing) {
      const h = document.createElement("div");
      h.textContent = "Recent";
      h.style.cssText = "color:#4d5f5c;margin-top:2px";
      list.appendChild(h);
      for (const t of rec) list.appendChild(chip(t, "recent"));
      const h2 = document.createElement("div");
      h2.textContent = chest.set;
      h2.style.cssText = "color:#4d5f5c;margin-top:2px";
      list.appendChild(h2);
    }
    (chest.sets[chest.set] || []).forEach((t, i) => {
      if (shown(t)) list.appendChild(chip(t, "set", i));
    });
    const del = panel.querySelector("#qsDelTool");
    if (del) del.style.background = removing ? "#a33" : "";
    if (del) del.style.color = removing ? "#fff" : "";
  }

  // Use a tool: its name goes in the name box and its colour on what is
  // clicked out; with Apply to tapped on, tapped measurements become it
  function useChestTool(t) {
    const mk = markKind(t);
    if (mk) {                  // a markup: the editing tools draw it
      noteRecent(t);
      if (state.tool) setTool(state.tool);      // the takeoff tool steps aside
      window.QSEdit.useTool(mk, t);
      return;
    }
    const kind = WEB_KIND[t.tool];
    if (!kind) return;
    noteRecent(t);
    if (panel.querySelector("#qsApply").checked) {
      chest.apply = t;
      if (state.tool !== "apply") setTool("apply");
      else hint();
      renderChest();
      return;
    }
    const g = panel.querySelector("#qsGroup");
    const name = String(t.subject || t.name).slice(0, 60);
    g.value = name;
    setDims(t);
    state.color = okColor(t.color) ? { group: name, color: t.color.slice() } : null;
    if (state.tool !== kind) setTool(kind);
    renderChest();
    say("Tool Chest: " + t.name + ". " + (kind === "count" ?
      "Tap each one." : "Tap the corners; Done to finish."));
  }

  // a Wall Area tool fills Wall height, a Volume tool Depth; others clear them
  function setDims(t) {
    const dm = toolDims(t);
    const h = panel.querySelector("#qsHeight"), d = panel.querySelector("#qsDepth");
    if (h) h.value = dm.h ? dimText(dm.h) : "";
    const ov = panel.querySelector("#qsOpen");
    if (ov) ov.value = dm.ot || "";
    if (d) d.value = dm.d ? dimText(dm.d) : "";
    const pv = panel.querySelector("#qsPitch");
    if (pv) pv.value = "";
    const rv = panel.querySelector("#qsRise");
    if (rv) rv.value = dm.r ? dimText(dm.r) : "";
  }

  // what is being clicked out now, kept as a tool in "My Tools"
  function saveAsTool() {
    const kind = ["length", "area", "count"].includes(state.tool) ? state.tool
      : null;
    const name = group();
    if (!kind || !name) {
      say("Pick Length, Area or Count and type a name first; then Save " +
          "as tool keeps them as one tool.");
      return;
    }
    // with a Wall height or Depth typed: a Wall Area or Volume tool (Dec 22)
    const hv = panel.querySelector("#qsHeight"), dv = panel.querySelector("#qsDepth");
    const openText = () => {
      const ov = panel.querySelector("#qsOpen");
      const tx = ov ? String(ov.value).trim() : "";
      return tx && openingsOf(tx, "ft") > 0 ? tx : "";
    };
    const dh = kind === "length" && hv ? dimOf(hv.value) : null;
    const dd = kind === "area" && dv ? dimOf(dv.value) : null;
    const tool = dh ? "measure_wall" : dd ? "measure_volume" : { length: "measure_polylength", area: "measure_area",
                   count: "count" }[kind];
    let color = state.color && state.color.group === name ? state.color.color
      : null;
    if (!color) {
      let sum = 0;
      for (const ch of name) sum += ch.codePointAt(0);
      color = PALETTE[sum % PALETTE.length].slice();
    }
    const set = chest.sets["My Tools"] || (chest.sets["My Tools"] = []);
    const t = cleanTool(Object.assign({ name, tool, color, subject: name },
      dh ? { height: dimText(dh) } : {}, dd ? { depth: dimText(dd) } : {},
      dh && openText() ? { openings: openText() } : {}));
    const at = set.findIndex((x) => x.name === name && x.tool === tool);
    if (at >= 0) set[at] = t; else set.push(t);
    chest.set = "My Tools";
    saveChest();
    renderChest();
    say("Saved '" + name + "' in My Tools.");
  }

  function toolbarButton() {
    const right = document.getElementById("toolbarViewerRight");
    if (!right || document.getElementById("qsTakeoffBtn")) return;
    const b = document.createElement("button");
    b.id = "qsTakeoffBtn";
    b.type = "button";
    b.textContent = "Takeoff";
    b.title = "Set a scale and measure lengths, areas and counts";
    b.style.cssText = "margin:0 2px;padding:0 10px;height:28px;border:1px " +
      "solid #bd2322;border-radius:4px;background:#fff;color:#bd2322;" +
      "font:600 13px system-ui,sans-serif;cursor:pointer;white-space:nowrap";
    b.addEventListener("click", () => {
      dock(panel.hidden);
      if (panel.hidden) setTool(null);
      showPanel();
    });
    const open = document.getElementById("qsOpen");
    right.insertBefore(b, open ? open.nextSibling : right.firstChild);
  }

  // Right-click (or a long press) on a measured area: Cut-out (it was
  // hard to find on the toolbar alone)
  function areaMenu(e) {
    // the website's right-click menu (web-rfipin.js) has Cut-out in it
    if (e.defaultPrevented) return;
    const div = e.target && e.target.closest && e.target.closest(".page[data-page-number]");
    if (!div || !state.marks.length) return;
    const page = Number(div.dataset.pageNumber) - 1;
    const pv = view(page);
    if (!pv || !pv.viewport) return;
    const r = (div.querySelector(".canvasWrapper") || div).getBoundingClientRect();
    const p = pv.viewport.convertToPdfPoint(e.clientX - r.left, e.clientY - r.top);
    const i = markAt(state.marks, page, p, 6 / (pv.viewport.scale || 1));
    if (i < 0 || state.marks[i].type !== "area") return;
    e.preventDefault();
    closeAreaMenu();
    const m = document.createElement("div");
    m.id = "qsAreaMenu";
    m.style.cssText = "position:fixed;z-index:200001;left:" + e.clientX + "px;top:" +
      e.clientY + "px;background:#fff;border:1px solid #9fb3b0;border-radius:6px;" +
      "box-shadow:0 2px 8px rgba(0,0,0,.25);padding:4px;font:13px system-ui,sans-serif";
    const b = document.createElement("button");
    b.type = "button";
    b.id = "qsAreaCutout";
    b.textContent = "Cut-out (deduct from this area)";
    b.style.cssText = "display:block;border:0;background:none;padding:7px 10px;" +
      "font:600 13px system-ui,sans-serif;color:#bd2322;cursor:pointer;white-space:nowrap";
    b.addEventListener("click", () => {
      closeAreaMenu();
      if (panel && panel.hidden) { dock(true); showPanel(); }
      if (state.tool !== "cutout") setTool("cutout");
    });
    m.appendChild(b);
    document.body.appendChild(m);
    setTimeout(() => document.addEventListener("pointerdown", awayFromMenu, true), 0);
  }

  function awayFromMenu(e) {
    const m = document.getElementById("qsAreaMenu");
    if (m && !m.contains(e.target)) closeAreaMenu();
  }

  function closeAreaMenu() {
    const m = document.getElementById("qsAreaMenu");
    if (m) m.remove();
    document.removeEventListener("pointerdown", awayFromMenu, true);
  }

  function start() {
    app = window.PDFViewerApplication;
    restore();
    build();
    toolbarButton();
    document.addEventListener("contextmenu", areaMenu);
    app.eventBus.on("pagerendered", (e) => draw(e.pageNumber - 1));
    app.eventBus.on("pagechanging", showPanel);
    app.eventBus.on("pagesloaded", drawAll);
    document.addEventListener("keydown", (e) => {
      // the same keys as QuantiSheet: Shift+L, Shift+A, Shift+C (while
      // the takeoff column is open, and not while typing in a box)
      const typing = /^(INPUT|SELECT|TEXTAREA)$/.test(
        (e.target && e.target.tagName) || "") ||
        (e.target && e.target.isContentEditable);
      const key = { L: "length", A: "area", C: "count" }[e.key];
      if (key && e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey &&
          !typing && !panel.hidden) {
        e.preventDefault();
        e.stopPropagation();
        setTool(key);
        return;
      }
      if (!state.tool) return;
      // (Command Search's own Esc closes only it)
      if (e.target && e.target.closest && e.target.closest("#qsCmd")) return;
      if (e.key === "Escape") escape();
      else if (e.key === "Enter" && !typing) finish();
    }, true);
    if (state.marks.length) dock(true);
    // a phone turned on its side: the column moves between bottom and side
    if (window.matchMedia) {
      window.matchMedia("(max-width: 699px)").addEventListener("change",
        () => { if (!panel.hidden) dock(true); });
    }
    showPanel();
  }

  if (typeof module !== "undefined") {          // the tests, outside a page
    module.exports = { pathLength, polygonArea, PRESETS, data, totals, setPageMult, multOf, load,
                       state, markAt, parseLength, scaleInText, lineEnds,
                       gridOf, nearest, nearestDrawn, square, cornerAt, PALETTE,
                       colorFor, cleanTool, readSets, writeSets, fitsMark,
                       applyTool, DEFAULT_SETS, WEB_KIND, okColor, alsoItems,
                       offsetPoints, realPts, dimOf, dimIn, amount, preview, toolDims, pitchOf, openingsOf, setVertical, ppuIn, copyAs, copyOffset, WEB_MARK };
    return;
  }
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("takeoff:", e));
  });
  // Switch to another PDF's takeoff (the web version: one page address,
  // many files). Whatever was being clicked out is dropped; the new
  // file's kept takeoff, if any, comes back.
  function useKey(key) {
    KEY = "qs-takeoff:" + key;
    state.scales = {};
    state.everyPage = null;
    state.marks = [];
    state.pageMult = {};
    state.standard = "none";
    try {
      const std = shelf().getItem(KEY + "|std");
      if (std && std in STD_VOIDS) state.standard = std;
    } catch (e) { /* private window */ }
    state.now = null;
    state.hover = null;
    state.tool = null;
    history.length = 0;
    snaps.clear();
    said.clear();
    restore();
    stampScales();
    if (panel) {
      if (state.marks.length) dock(true);
      showPanel();
      hint();
    }
    if (app && app.pdfViewer) drawAll();
  }

  // The pages were reordered, deleted or added (the web version's page
  // tools): `order` lists, for each page of the new document, the old
  // page index it came from (null for a page that is new). Measurements
  // and scales follow their page; those on a deleted page go.
  function remapPages(order) {
    const to = {};
    order.forEach((old, i) => { if (old !== null && old !== undefined) to[old] = i; });
    state.now = null;
    state.hover = null;
    state.marks = state.marks.filter((m) => m.page in to)
      .map((m) => Object.assign({}, m, { page: to[m.page] }));
    const sc = {};
    for (const [k, v] of Object.entries(state.scales)) {
      if (k in to) sc[to[k]] = v;
    }
    state.scales = sc;
    const pm = {};
    for (const [k, v] of Object.entries(state.pageMult)) {
      if (k in to) pm[to[k]] = v;
    }
    state.pageMult = pm;
    state.areas = state.areas.filter((a) => a.page in to).map((a) => Object.assign({}, a, { page: to[a.page] }));
    state.regions = state.regions.filter((r) => r.page in to).map((r) => Object.assign({}, r, { page: to[r.page] }));
    snaps.clear();
    keep();
    return state.marks.length;
  }

  // A job file's takeoff (the web version's Open Job): replaces what is
  // shown. d = {scales: [{page, all, ppu, unit, name}], marks: [...]};
  // marks may carry the web version's own fields (desk, deskPts).
  function load(d, how) {
    // a job's own takeoff wins over what the browser kept; the practice
    // drawing's own scale leaves the question open
    if (!(how && how.keepOffer)) hideKept();
    state.now = null;
    state.hover = null;
    state.scales = {};
    state.everyPage = null;
    state.pageMult = {};
    for (const pm of (d && d.page_mult) || []) {
      if (pm && Number.isInteger(pm.page)) state.pageMult[pm.page] = pm.n;
    }
    state.pageMult = cleanMult(state.pageMult);
    if (d && typeof d.standard === "string" && d.standard in STD_VOIDS) state.standard = d.standard;
    for (const sc of (d && d.scales) || []) {
      const v = { ppu: sc.ppu, unit: sc.unit, name: sc.name || "" };
      if (sc.ppu_y > 0 && sc.ppu_y !== sc.ppu) { v.ppu_y = sc.ppu_y; v.y_axis = sc.y_axis === "x" ? "x" : "y"; }
      if (sc.all) state.everyPage = v;
      else state.scales[sc.page] = v;
    }
    state.marks = ((d && d.marks) || []).filter((m) => m && Array.isArray(m.pts))
      .map((m) => fromSaved(Object.assign({}, m, { pts: m.pts.map((p) => [p[0], p[1]]) })));
    state.areas = cleanAreas(d && d.areas);
    state.regions = cleanRegions(d && d.regions);
    history.length = 0;
    stampScales();
    snaps.clear();
    keep();
    if (app && app.pdfViewer) drawAll();
    if (panel) {
      if (state.marks.length) dock(true);
      showPanel();
      hint();
    }
    return state.marks.length;
  }

  window.QSTakeoff = { data, totals, useKey,
                       // the job's measurement standard (gap 31)
                       standard: () => state.standard,
                       setStandard: (std) => {
                         if (!(std in STD_VOIDS) && std !== "none") return false;
                         state.standard = std;
                         try { shelf().setItem(KEY + "|std", std); } catch (e) { /* this page only */ }
                         changed();
                         return true;
                       },
                       load, clearRevised, revised: () => state.marks.filter((m) => m.rv).length,
                       marksFull: () => state.marks.map((m) => Object.assign({}, m,
                         { pts: m.pts.map((p) => [p[0], p[1]]) })),
                       stop: () => { if (state.tool) setTool(state.tool); },
                       // the tool in use, and one put in hand (Command Search)
                       tool: () => state.tool,
                       use: (t) => { if (state.tool !== t) setTool(t); },
                       escape: () => escape(),
                       undo: () => undo(),
                       setScaleAsk: (page, sc, every, how) => setScale(page, scaleCopy(sc), !!every, how),
                       // scales found for several pages at once (the web
                       // version's Auto Scale): [{page, ppu, unit, name}]
                       setScales: (list) => {
                         let n = 0;
                         for (const sc of list || []) {
                           if (!sc || !(sc.ppu > 0) || !UNITS.includes(sc.unit) ||
                               !Number.isInteger(sc.page) || sc.page < 0) continue;
                           state.scales[sc.page] = { ppu: sc.ppu, unit: sc.unit,
                                                     name: String(sc.name || "") };
                           n++;
                         }
                         if (n) changed();
                         if (panel) { showPanel(); hint(); }
                         return n;
                       },
                       scaleOf: (page) => scaleFor(page),
                       remapPages,
                       // one page's takeoff as drawn on screen (Print Preview
                       // lays it over the page: web-print.js), with the size
                       // and turn of the view it was drawn for
                       pageLayer: (page) => {
                         const pv = view(page);
                         if (!pv || !pv.div || !pv.viewport) return null;
                         draw(page);
                         const svg = pv.div.querySelector("svg.qsTakeoff");
                         return svg ? { svg, width: pv.viewport.width, height: pv.viewport.height,
                                        rotation: pv.viewport.rotation || 0 } : null;
                       },
                       // the whole takeoff as text, and put back from it
                       // (the web version's Undo of a page change)
                       snapshot: () => JSON.stringify({ scales: state.scales, everyPage: state.everyPage,
                                                        marks: state.marks, pageMult: state.pageMult, areas: state.areas, regions: state.regions }),
                       restore: (text) => {
                         const d = JSON.parse(text);
                         state.now = null;
                         state.hover = null;
                         state.scales = d.scales || {};
                         state.everyPage = d.everyPage || null;
                         state.marks = d.marks || [];
                         state.pageMult = cleanMult(d.pageMult);
                         state.areas = cleanAreas(d.areas);
                         state.regions = cleanRegions(d.regions);
                         snaps.clear();
                         keep();
                         if (app && app.pdfViewer) drawAll();
                       },
                       count: () => state.marks.length,
                       // Takeoff Areas (Dec 23)
                       areas: () => state.areas.map((a) => Object.assign({}, a, { pts: a.pts.map((p) => [p[0], p[1]]) })),
                       regions: () => state.regions.map((r) => Object.assign({}, r, { pts: r.pts.map((p) => [p[0], p[1]]), sc: Object.assign({}, r.sc) })),
                       byArea: () => byArea(),
                       areasCsv: () => areasCsv(),
                       // Typical Sheet: {page: n} for the pages that count more than once
                       pageMults: () => Object.assign({}, state.pageMult),
                       pageMult: (page) => multOf(page),
                       setPageMult: (page, n) => setPageMult(page, n),
                       // the measurement under a PDF point of a page (the
                       // website's right-click menu), and taking it out
                       markNear: (page, p) => {
                         const pv = view(page);
                         const i = markAt(state.marks, page, p, 6 / ((pv && pv.viewport && pv.viewport.scale) || 1));
                         if (i < 0) return null;
                         const m = state.marks[i];
                         return { i, type: m.type, group: m.group || "", page: m.page };
                       },
                       removeMark: (i) => {
                         if (!(i >= 0 && i < state.marks.length)) return false;
                         remember();
                         state.marks.splice(i, 1);
                         changed();
                         return true;
                       },
                       cutout: () => {
                         if (panel && panel.hidden) { dock(true); showPanel(); }
                         if (state.tool !== "cutout") setTool("cutout");
                       },
                       keptOffered: () => !!offered, bringBack, startFresh,
                       // Aerial Site Takeoff (web-site.js, Dec 12): a
                       // photo page's own scale, and the outlines ticked
                       // from Find Turf & Pavement as measurements
                       scaleOf: (page) => scaleFor(page),
                       setScale: (page, sc) => {
                         if (!sc || !(sc.ppu > 0) || !UNITS.includes(sc.unit)) return false;
                         setScale(page, { ppu: sc.ppu, unit: sc.unit, name: String(sc.name || "") }, false);
                         return true;
                       },
                       addMarks: (list) => {
                         let n = 0;
                         remember();
                         for (const m of list || []) {
                           if (!m || !["area", "length", "count"].includes(m.type) ||
                               !Array.isArray(m.pts) || !m.pts.length) continue;
                           state.marks.push(Object.assign({ page: m.page, type: m.type,
                             group: String(m.group || ""), pts: m.pts.map((p) => [p[0], p[1]]) },
                           okColor(m.color) ? { color: m.color.slice() } : {}));
                           n++;
                         }
                         if (!n) history.pop();
                         if (n) {
                           changed();
                           if (panel) { dock(true); showPanel(); }
                         }
                         return n;
                       },
                       open: () => { if (panel) { dock(true); showPanel(); } },
                       // one-click assemblies (Dec 28): a takeoff group's
                       // marks of one kind put under an assembly's name,
                       // one undo step (web-estimate.js prices it first)
                       priceAs: (group, type, name) => {
                         name = String(name || "").trim().slice(0, 60);
                         const hit = state.marks.filter((m) => (m.group || "") === String(group || "") &&
                           (!type || m.type === type));
                         if (!name || !hit.length) return 0;
                         remember();
                         for (const m of hit) m.group = name;
                         changed();
                         return hit.length;
                       },
                       // measure with an assembly (the web's Assemblies
                       // Take Off, as the desktop's): its name goes on the
                       // takeoff, so its parts and costs fill in
                       takeWith: (name, measure, chestTool) => {
                         if (!panel) return false;
                         dock(true); showPanel();
                         const g = panel.querySelector("#qsGroup");
                         if (g) { g.value = String(name || ""); g.dispatchEvent(new Event("input")); }
                         setDims(chestTool || {});
                         const tool = { length: "length", area: "area", count: "count" }[measure] || "length";
                         if (state.tool !== tool) setTool(tool);
                         return true;
                       } };
})();
