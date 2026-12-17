// QuantiSheet on the web - form calculations (Dec 11).
// A fillable form's totals work themselves out as it is filled in, on
// the web, iPhone, iPad and Android, as they do on the desktop.
//
// Scripts inside a PDF never run here (web-qs.js turns PDF.js scripting
// off). Instead this reads the standard calculations and number formats
// PDF programs (and QuantiSheet's Field Calculations) write, and works them out
// itself, with no eval and no script engine:
//   AFSimple_Calculate("SUM" | "PRD" | "AVG" | "MIN" | "MAX", [fields])
//   /** BVCALC Labor + Material * 1.1 EVCALC **/  (simplified notation:
//       field names, numbers, + - * / and brackets)
//   AFNumber_Format(decimals, sepStyle, negStyle, 0, "$", true)
//   AFPercent_Format(decimals, sepStyle)
// A calculation written as a script of its own is not run, and the page
// says so once, so a total is never shown as worked out when it wasn't.
// The field keeps the number (1760.275); what it shows, on screen and
// in the saved PDF, is the formatted amount ($1,760.28).
(function () {
  "use strict";
  let app = null, model = null, loading = null, timer = 0, told = false;

  // ---- reading the form's scripts -----------------------------------------
  function strings(text) {
    const out = [];
    const re = /"((?:[^"\\]|\\.)*)"|'((?:[^'\\]|\\.)*)'/g;
    let m;
    while ((m = re.exec(text || ""))) out.push((m[1] !== undefined ? m[1] : m[2]).replace(/\\(.)/g, "$1"));
    return out;
  }

  function parseCalc(js) {
    js = String(js || "").trim();
    if (!js) return null;
    let m = /\/\*\*\s*BVCALC\s+([\s\S]*?)\s+EVCALC\s*\*\*\//.exec(js);
    if (m) return { op: "SFN", expr: m[1].trim() };
    m = /AFSimple_Calculate\(\s*["'](SUM|PRD|AVG|MIN|MAX)["']\s*,\s*(?:new\s+Array\s*\(([\s\S]*?)\)|\[([\s\S]*?)\])\s*\)/.exec(js);
    if (m) return { op: m[1], fields: strings(m[2] !== undefined ? m[2] : m[3]) };
    return { op: "CUSTOM" };
  }

  function parseFormat(js) {
    js = String(js || "").trim();
    let m = /AFNumber_Format\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*["']([\s\S]*?)["']\s*,\s*(true|false)\s*\)/.exec(js);
    if (m) return { kind: "number", dec: +m[1], sep: +m[2], neg: +m[3], sym: m[5], pre: m[6] === "true" };
    m = /AFPercent_Format\(\s*(\d+)\s*,\s*(\d+)/.exec(js);
    if (m) return { kind: "percent", dec: +m[1], sep: +m[2] };
    return null;
  }

  // ---- numbers ---------------------------------------------------------------
  // what AFMakeNumber makes of a field's text: "$1,234.50" -> 1234.5,
  // "(12)" -> -12, "" or words -> null (worked as 0)
  function toNumber(v) {
    if (typeof v === "number") return isFinite(v) ? v : null;
    let s = String(v == null ? "" : v).trim();
    if (!s) return null;
    let neg = false;
    if (/^\(.*\)$/.test(s)) { neg = true; s = s.slice(1, -1); }
    s = s.replace(/[\s$€£¥%]/g, "");
    if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(s)) s = s.replace(/\./g, "").replace(",", ".");
    else s = s.replace(/,/g, "");
    if (!/^[-+]?(\d+\.?\d*|\.\d+)$/.test(s)) return null;
    const n = parseFloat(s);
    return neg ? -n : n;
  }

  function group(intPart, sep) {
    return intPart.replace(/\B(?=(\d{3})+(?!\d))/g, sep);
  }

  function format(n, f) {
    if (n == null || !f) return null;
    if (f.kind === "percent") {
      const t = (Math.abs(n) * 100).toFixed(f.dec);
      const [i, d] = t.split(".");
      const body = (f.sep === 0 ? group(i, ",") : i) + (d ? "." + d : "");
      return (n < 0 ? "-" : "") + body + "%";
    }
    const t = Math.abs(n).toFixed(f.dec);
    let [i, d] = t.split(".");
    const thou = f.sep === 0 ? "," : f.sep === 2 ? "." : "";
    const point = f.sep >= 2 ? "," : ".";
    let body = group(i, thou) + (d ? point + d : "");
    if (f.sym) body = f.pre ? f.sym + body : body + f.sym;
    const negative = n < 0 && +t !== 0;
    if (!negative) return body;
    return f.neg >= 2 ? "(" + body + ")" : "-" + body;
  }

  function raw(n) {
    if (n == null || !isFinite(n)) return "";
    return String(+n.toFixed(10));
  }

  // ---- simplified field notation ---------------------------------------
  function tokens(expr, names) {
    const byLen = names.slice().sort((a, b) => b.length - a.length);
    const out = [];
    let i = 0;
    while (i < expr.length) {
      const ch = expr[i];
      if (/\s/.test(ch)) { i++; continue; }
      if ("+-*/()".includes(ch)) { out.push(["op", ch]); i++; continue; }
      const num = /^(\d+(\.\d*)?|\.\d+)/.exec(expr.slice(i));
      if (num && !byLen.some((n) => /^\d/.test(n) && expr.startsWith(n, i))) {
        out.push(["num", parseFloat(num[0])]);
        i += num[0].length;
        continue;
      }
      const rest = expr.slice(i).replace(/\\ /g, " ");
      const hit = byLen.find((n) => rest.startsWith(n) &&
        (rest.length === n.length || !/[A-Za-z0-9_.]/.test(rest[n.length])));
      if (!hit) throw new Error("unknown field");
      out.push(["field", hit]);
      let typed = 0, k = i;
      while (typed < hit.length) {
        if (expr[k] === "\\" && expr[k + 1] === " ") k++;
        k++; typed++;
      }
      i = k;
    }
    return out;
  }

  // expr := term (+|- term)* ; term := unary (*|/ unary)* ;
  // unary := - unary | ( expr ) | number | field
  function evaluate(toks, value) {
    let p = 0;
    const peek = () => toks[p], next = () => toks[p++];
    function unary() {
      const t = next();
      if (!t) throw new Error("ends early");
      if (t[0] === "op" && t[1] === "-") return -unary();
      if (t[0] === "op" && t[1] === "+") return unary();
      if (t[0] === "op" && t[1] === "(") {
        const v = expr();
        const c = next();
        if (!c || c[1] !== ")") throw new Error("( not closed");
        return v;
      }
      if (t[0] === "num") return t[1];
      if (t[0] === "field") return value(t[1]) || 0;
      throw new Error("bad");
    }
    function term() {
      let v = unary();
      while (peek() && peek()[0] === "op" && "*/".includes(peek()[1])) {
        const o = next()[1], r = unary();
        v = o === "*" ? v * r : v / r;
      }
      return v;
    }
    function expr() {
      let v = term();
      while (peek() && peek()[0] === "op" && "+-".includes(peek()[1])) {
        const o = next()[1], r = term();
        v = o === "+" ? v + r : v - r;
      }
      return v;
    }
    const v = expr();
    if (p !== toks.length) throw new Error("extra");
    return v;
  }

  function simple(op, nums) {
    const xs = nums.map((n) => (n == null ? 0 : n));
    if (!xs.length) return 0;
    if (op === "SUM") return xs.reduce((a, b) => a + b, 0);
    if (op === "PRD") return xs.reduce((a, b) => a * b, 1);
    if (op === "AVG") return xs.reduce((a, b) => a + b, 0) / xs.length;
    if (op === "MIN") return Math.min(...xs);
    if (op === "MAX") return Math.max(...xs);
    return null;
  }

  // ---- the open form -----------------------------------------------------
  async function load() {
    const doc = app && app.pdfDocument;
    if (!doc) return null;
    let objs = null, order = null;
    try { objs = await doc.getFieldObjects(); } catch (e) { objs = null; }
    if (!objs) return { fields: {}, calcs: [], formats: {}, custom: 0 };
    try { order = await doc.getCalculationOrderIds(); } catch (e) { order = null; }
    const fields = {}, calcs = [], formats = {};
    let custom = 0;
    const names = Object.keys(objs);
    for (const name of names) {
      const list = (objs[name] || []).filter((o) => o && o.id);
      if (!list.length) continue;
      const first = list.find((o) => o.actions) || list[0];
      const acts = first.actions || {};
      fields[name] = { ids: list.map((o) => o.id), value: first.value };
      const fmt = parseFormat((acts.Format || []).join("\n"));
      if (fmt) formats[name] = fmt;
      const c = parseCalc((acts.Calculate || []).join("\n"));
      if (!c) continue;
      if (c.op === "CUSTOM") { custom++; continue; }
      if (c.op === "SFN") {
        try { c.toks = tokens(c.expr, names); } catch (e) { custom++; continue; }
      }
      calcs.push({ name, calc: c, ids: fields[name].ids });
    }
    // the form's own calculation order first, then the rest
    if (order && order.length) {
      const pos = (c) => { const k = order.findIndex((id) => c.ids.includes(id)); return k < 0 ? 1e9 : k; };
      calcs.sort((a, b) => pos(a) - pos(b));
    }
    return { fields, calcs, formats, custom };
  }

  function storage() { return app.pdfDocument.annotationStorage; }

  function valueOf(name) {
    const f = model.fields[name];
    if (!f) return null;
    const v = storage().getValue(f.ids[0], { value: f.value }).value;
    return toNumber(Array.isArray(v) ? v[0] : v);
  }

  // A calculated field is read-only, and PDF.js draws a read-only field
  // from the picture saved in the PDF (the old total) with its box
  // hidden: the box is shown instead, with the new amount in it.
  const worked = new Map();            // id -> text shown
  function paint(id) {
    const text = worked.get(id);
    for (const el of document.querySelectorAll('[data-element-id="' + id + '"]')) {
      if (!("value" in el) || el === document.activeElement) continue;
      el.value = text;
      if (el.hidden) { el.hidden = false; el.classList.add("qsCalcShown"); }
      const pic = el.parentElement && el.parentElement.querySelector("canvas.annotationContent");
      if (pic) pic.style.visibility = "hidden";
    }
  }

  function show(ids, rawText, shown) {
    for (const id of ids) {
      storage().setValue(id, { value: rawText, formattedValue: shown });
      worked.set(id, shown != null ? shown : rawText);
      paint(id);
    }
  }

  function recalc() {
    if (!model) return 0;
    let n = 0;
    for (const c of model.calcs) {
      let v = null;
      try {
        if (c.calc.op === "SFN") v = evaluate(c.calc.toks, valueOf);
        else v = simple(c.calc.op, c.calc.fields.map(valueOf));
      } catch (e) { v = null; }
      if (v == null || !isFinite(v)) v = null;
      const r = raw(v);
      show(c.ids, r, format(v, model.formats[c.name]));
      n++;
    }
    if (model.custom && !told) {
      told = true;
      const t = model.custom === 1 ? "1 total on this form is" : model.custom + " totals on this form are";
      if (window.QSWeb && window.QSWeb.tell) {
        window.QSWeb.tell(t + " worked out by a script of its own, which the web version doesn't run. Check it, or open the form in QuantiSheet on a computer.");
      }
    }
    return n;
  }

  // a typed amount in a formatted field shows formatted once you leave it
  function formatTyped(el) {
    const id = el.getAttribute("data-element-id");
    if (!id || !model) return;
    for (const [name, f] of Object.entries(model.fields)) {
      if (!f.ids.includes(id) || !model.formats[name]) continue;
      const n = toNumber(el.value);
      if (n == null) return;
      const shown = format(n, model.formats[name]);
      storage().setValue(id, { value: el.value, formattedValue: shown });
      el.dataset.qsRaw = el.value;
      el.value = shown;
      return;
    }
  }

  async function ensure() {
    if (model) return model;
    if (!loading) loading = load().then((m) => { model = m; return m; });
    return loading;
  }

  function changed(e) {
    const el = e.target;
    if (!el || !el.closest || !el.closest(".annotationLayer")) return;
    clearTimeout(timer);
    const blur = e.type === "change" || e.type === "blur";
    timer = setTimeout(async () => {
      await ensure();
      if (!model || (!model.calcs.length && !Object.keys(model.formats).length && !model.custom)) return;
      recalc();
      if (blur) formatTyped(el);
    }, blur ? 0 : 60);
  }

  function focused(e) {
    const el = e.target;
    if (el && el.dataset && el.dataset.qsRaw !== undefined && el.closest && el.closest(".annotationLayer")) {
      el.value = el.dataset.qsRaw;
      delete el.dataset.qsRaw;
    }
  }

  function css() {
    const st = document.createElement("style");
    st.textContent = ".annotationLayer input.qsCalcShown{background:transparent!important;" +
      "border:none!important;color:#000!important;opacity:1!important;cursor:default}";
    document.head.appendChild(st);
  }

  function start() {
    app = window.PDFViewerApplication;
    css();
    // a page drawn again (scrolled back to, zoomed) keeps its worked totals
    app.eventBus.on("annotationlayerrendered", () => { for (const id of worked.keys()) paint(id); });
    document.addEventListener("input", changed, true);
    document.addEventListener("change", changed, true);
    document.addEventListener("blur", changed, true);
    document.addEventListener("focus", focused, true);
    app.eventBus.on("documentloaded", () => { model = null; loading = null; told = false; worked.clear(); });
  }

  window.QSFormCalc = { parseCalc, parseFormat, toNumber, format, tokens, evaluate, simple, recalc: async () => { await ensure(); return recalc(); } };
  if (typeof document !== "undefined") {
    document.addEventListener("webviewerloaded", () => {
      window.PDFViewerApplication.initializedPromise.then(start)
        .catch((e) => console.error("formcalc:", e));
    });
  }
})();
