// QuantiSheet on the web - Translate Document (Dec 10). A translated copy
// of the open PDF: drawings, pictures, tables, markups and takeoff stay
// where they are and the words are replaced in place, by the desktop's own
// code (app/translate_doc.py through app/webapi_translate.py and
// web-py.js). Numbers, dimensions and sheet numbers are left as they are.
//
// The words are translated here, on this device, by the Bergamot engine
// (the one Firefox translates pages with) and Mozilla's language models,
// loaded from this same site's translate/ folder the first time a
// language is used (about 25 MB for each direction). Nothing is uploaded:
// the PDF and its words never leave the page.
//
// The copy is opened again by PDF.js - a different PDF reader - before it
// is offered; the PDF open here is never changed. A machine translation
// can be wrong, so each page is marked as one (it can be turned off).
(function () {
  "use strict";
  const IN = "/job/translate-in.pdf", OUT = "/job/translate-out.pdf";
  const CHUNK = 12;                       // texts handed to the engine at a time
  let box = null, app = null, busy = false, stop = false;
  let reg = null;                         // translate/models.json
  let worker = null, loaded = [];         // the engine and the pairs it holds
  let calls = 0;
  const waiting = new Map();

  const SVG = (d) => "<svg viewBox='0 0 24 24' width='24' height='24' aria-hidden='true' fill='none' " +
    "stroke='currentColor' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>" + d + "</svg>";
  // an A and a second alphabet's letter, with an arrow between
  const ICON = SVG("<path d='M3 18l4-11 4 11M4.5 14h5'/><path d='M13 12h5m-2-2l2 2-2 2'/><path d='M15 5h6M18 5c0 3-1.5 5-3 6M16.5 8c.8 1.5 2 2.5 4 3'/>");

  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function W() { return window.QSWeb || {}; }
  function baseName() { return ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, ""); }
  function site(rel) { return new URL("../../" + rel, document.baseURI).href; }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsTranslate{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsTranslate .box{background:#fff;border-radius:8px;width:min(600px,96vw);max-height:94vh;display:flex;" +
      "flex-direction:column;font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsTranslate .hd{display:flex;align-items:center;gap:8px;padding:10px 14px;border-bottom:1px solid #d5dedc}" +
      "#qsTranslate .hd b{font-size:16px;margin-right:auto}" +
      "#qsTranslate .body{overflow:auto;padding:10px 14px;-webkit-overflow-scrolling:touch}" +
      "#qsTranslate p{margin:0 0 10px}" +
      "#qsTranslate .row{display:flex;flex-wrap:wrap;gap:10px;align-items:flex-end;margin:0 0 10px}" +
      "#qsTranslate .f{display:flex;flex-direction:column;gap:2px;flex:1;min-width:140px}" +
      "#qsTranslate .f span{font-size:13px;color:#4d5f5c}" +
      // 16 px text: an iPhone doesn't zoom the page when a field is tapped
      "#qsTranslate select,#qsTranslate input[type=text]{min-height:44px;box-sizing:border-box;border:1px solid #9fb3af;" +
      "border-radius:5px;padding:0 10px;font:16px system-ui,-apple-system,sans-serif;width:100%;background:#fff;color:#1d2b29}" +
      "#qsTranslate label.ck{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer}" +
      "#qsTranslate label.ck input{width:22px;height:22px;margin:0;flex:none}" +
      "#qsTranslate label.ck input[type=text]{width:140px;height:auto;flex:none}" +
      "#qsTranslate button.b{min-height:44px;padding:0 16px;border:1px solid #0e6a60;border-radius:5px;background:#fff;" +
      "color:#0e6a60;font:600 15px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsTranslate button.go{background:#0e6a60;color:#fff}#qsTranslate button.b:disabled{opacity:.45;cursor:default}" +
      "#qsTranslate .msg{padding:8px 14px;min-height:20px;font-size:14px;color:#33443f;border-top:1px solid #e3e9e7;" +
      "white-space:pre-line;max-height:34vh;overflow:auto}" +
      "#qsTranslate .msg.warn{color:#b3261e;font-weight:600}#qsTranslate .msg.good{color:#0e6a60;font-weight:600}" +
      "#qsTranslate progress{width:100%;height:10px;display:block;margin:0 0 8px}" +
      "#qsTranslate .foot{padding:4px 14px 10px;font-size:12px;color:#5d6d69}" +
      "#qsTranslate .acts{display:flex;gap:8px;flex-wrap:wrap;padding:0 14px 10px}" +
      "@media (max-width:699px){#qsTranslate .box{width:100vw;height:100%;max-height:none;border-radius:0;" +
      "padding-bottom:env(safe-area-inset-bottom)}#qsTranslate .hd{padding-top:calc(10px + env(safe-area-inset-top))}}" +
      // the toolbar's own button is for the phone's More tools sheet; a
      // computer and an iPad reach it from the >> menu
      "html body:not(.qsPhone) #qsWebTranslate{display:none!important}";
    document.head.appendChild(s);
  }

  function say(t, kind) {
    const m = box && box.querySelector(".msg");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("warn", kind === "warn");
    m.classList.toggle("good", kind === "good");
  }
  function progress(k, n) {
    const p = box && box.querySelector("progress");
    if (!p) return;
    p.hidden = !n;
    if (n) { p.max = n; p.value = k; }
  }
  function setBusy(on) {
    busy = on;
    if (!box) return;
    for (const b of box.querySelectorAll("button.go,select,input")) b.disabled = on;
    box.querySelector("[data-a=stop]").hidden = !on;
  }

  function download(bytes, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: "application/pdf" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  // ---- the languages in this build ------------------------------------
  async function registry() {
    if (reg) return reg;
    let feats = {};
    try { feats = await (await fetch(site("version.json"), { cache: "no-store" })).json(); } catch (e) { /* none */ }
    if (!feats.translate || !feats.translate.length) {
      throw new Error("Translate Document isn't in this build of the web version yet.");
    }
    const r = await fetch(site("translate/models.json"), { cache: "no-store" });
    if (!r.ok) throw new Error("The language list couldn't be loaded.");
    reg = await r.json();
    return reg;
  }
  // the models a translation goes through: one, or two by way of English
  function route(from, to) {
    if (!reg || from === to) return null;
    if (reg.pairs[from + "-" + to]) return [[from, to]];
    if (from !== "en" && to !== "en" && reg.pairs[from + "-en"] && reg.pairs["en-" + to]) {
      return [[from, "en"], ["en", to]];
    }
    return null;
  }
  function langs(side) {
    const out = new Set();
    for (const pair of Object.keys(reg.pairs)) out.add(pair.split("-")[side]);
    // by way of English, any "from" reaches any "to"
    return [...out].sort((a, b) => (reg.languages[a] || a).localeCompare(reg.languages[b] || b));
  }
  function mb(pairs) {
    let n = 0;
    for (const [f, t] of pairs) {
      if (loaded.includes(f + "-" + t)) continue;
      for (const x of reg.pairs[f + "-" + t]) n += x.bytes;
    }
    return Math.round(n / 1e6);
  }

  // ---- the engine (a worker; the page stays usable) -------------------
  function engine() {
    if (worker) return worker;
    worker = new Worker(site("translate/translator-worker.js"));
    worker.addEventListener("message", (e) => {
      const { id, result, error } = e.data || {};
      const w = waiting.get(id);
      if (!w) return;
      waiting.delete(id);
      if (error) w.rej(new Error(error.message || "the translator failed")); else w.res(result);
    });
    worker.addEventListener("error", (e) => {
      const err = new Error("The translator stopped (" + ((e && e.message) || "it ran out of memory") + ").");
      for (const w of waiting.values()) w.rej(err);
      waiting.clear();
      endEngine();
    });
    return worker;
  }
  function ask(name, ...args) {
    return new Promise((res, rej) => {
      const id = ++calls;
      waiting.set(id, { res, rej });
      engine().postMessage({ id, name, args });
    });
  }
  function endEngine() {
    if (worker) { try { worker.terminate(); } catch (e) { /* gone */ } }
    worker = null; loaded = [];
    for (const w of waiting.values()) w.rej(new Error("stopped"));
    waiting.clear();
  }
  async function unpack(buf) {
    const b = new Uint8Array(buf);
    if (b[0] !== 0x1f || b[1] !== 0x8b) return buf;      // the server unpacked it already
    if (typeof DecompressionStream !== "function") {
      throw new Error("This browser is too old to unpack the language files. Update it and try again.");
    }
    const s = new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"));
    return await new Response(s).arrayBuffer();
  }
  async function file(pair, name) {
    const r = await fetch(site("translate/models/" + pair + "/" + name));
    if (!r.ok) throw new Error("A language file couldn't be loaded (" + name + ").");
    return unpack(await r.arrayBuffer());
  }
  async function prepare(pairs) {
    const want = pairs.map(([f, t]) => f + "-" + t);
    // one translation's models at a time: a phone has little memory
    if (loaded.some((p) => !want.includes(p))) endEngine();
    if (!worker) await ask("initialize", { cacheSize: 0 });
    for (const [from, to] of pairs) {
      const pair = from + "-" + to;
      if (loaded.includes(pair)) continue;
      const files = reg.pairs[pair];
      const get = async (kind) => {
        const out = [];
        for (const f of files) if (f.kind === kind) out.push(await file(pair, f.name));
        return out;
      };
      const model = (await get("model"))[0], lex = (await get("lex"))[0];
      const vocabs = await get("vocab");
      await ask("loadTranslationModel", { from, to },
        { model, shortlist: lex, vocabs: vocabs.length === 1 ? [vocabs[0], vocabs[0]] : vocabs });
      loaded.push(pair);
    }
  }

  // ---- the PDF as it stands (edits written in, as Save PDF writes it) --
  async function source() {
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    if (window.QSEdit && window.QSEdit.bake) {
      try { return (await window.QSEdit.bake()).bytes; } catch (e) { /* a protected PDF: its own bytes */ }
    }
    try { return await app.pdfDocument.saveDocument(); } catch (e) { return await app.pdfDocument.getData(); }
  }
  async function pdfEngine() {
    try {
      return await window.QSPy.ready((t) => say(t));
    } catch (e) {
      throw new Error("Translate Document needs the PDF engine, and it couldn't load: " + (e && e.message));
    }
  }
  // the copy, opened by PDF.js as someone receiving it would
  async function secondCheck(bytes, pages) {
    const task = window.pdfjsLib.getDocument({ data: bytes.slice(0), isEvalSupported: false, stopAtErrors: true });
    let d;
    try { d = await task.promise; } catch (e) { try { await task.destroy(); } catch (x) { /* gone */ } return "it doesn't open"; }
    try {
      if (d.numPages !== pages) return "it has " + d.numPages + " pages, not " + pages;
      await (await d.getPage(1)).getTextContent();
      return "";
    } catch (e) {
      return "its first page can't be read";
    } finally { await d.destroy(); }
  }

  function pageSpec() {
    const pick = box.querySelector("input[name=qsTrPages]:checked").value;
    if (pick === "this") return String(app.page || 1);
    if (pick === "some") {
      const t = box.querySelector("[data-a=pages]").value.trim();
      if (!t) throw new Error("Type the pages, like 1-5, 8.");
      return t;
    }
    return "";
  }

  async function run() {
    if (busy) return;
    const from = box.querySelector("[data-a=from]").value, to = box.querySelector("[data-a=to]").value;
    const pairs = route(from, to);
    if (!pairs) return say("Pick two different languages.", "warn");
    const language = reg.languages[to] || to;
    let pages;
    try { pages = pageSpec(); } catch (e) { return say(e.message, "warn"); }
    const mark = box.querySelector("[data-a=mark]").checked;
    stop = false;
    setBusy(true);
    progress(0, 0);
    try {
      say("Reading the PDF…");
      const bytes = await source();
      await pdfEngine();
      const found = await window.QSPy.call("translate_texts", { path: IN, language, pages, mark }, { [IN]: bytes });
      const texts = found.texts;
      const need = mb(pairs);
      say(need ? "Loading the language files (about " + need + " MB, kept by the browser after the first time)…"
        : "Starting the translator…");
      await prepare(pairs);
      const out = new Array(texts.length).fill("");
      const models = pairs.map(([f, t]) => ({ from: f, to: t }));
      let done = 0;
      for (let i = 0; i < texts.length && !stop; i += CHUNK) {
        say("Translating into " + language + " on this device… " + done + " of " + texts.length +
          " pieces of text. Stop keeps the pages done so far.");
        progress(done, texts.length);
        const part = texts.slice(i, i + CHUNK);
        let got;
        try {
          got = await ask("translate", { models, texts: part.map((text) => ({ text, html: false })) });
        } catch (e) {
          if (stop) break;
          throw e;
        }
        got.forEach((g, k) => { out[i + k] = (g && g.target && g.target.text) || ""; });
        done += part.length;
      }
      if (!done) { say("Stopped. Nothing was saved.", "warn"); return; }
      progress(texts.length, texts.length);
      say("Writing the translated copy…");
      const res = await window.QSPy.call("translate_apply",
        { path: IN, out: OUT, language, texts, translations: out, pages, mark, stopped: stop });
      const copy = await window.QSPy.readFile(OUT);
      say("Checking it with a second PDF reader…");
      const bad = await secondCheck(copy, res.pages);
      if (bad) { say("The translated copy didn't check out (" + bad + "), so nothing was saved.", "warn"); return; }
      const name = baseName() + " (" + language + ").pdf";
      download(copy, name);
      say(res.text + (res.warnings.length ? "\n" + res.warnings.map((w) => "- " + w).join("\n") : "") +
        "\nSaved " + name + ". The PDF open here is unchanged.", "good");
      if (W().tell) W().tell("Saved " + name);
    } catch (e) {
      console.error("translate:", e);
      say((e && e.message) || "That didn't work.", "warn");
    } finally {
      progress(0, 0);
      setBusy(false);
    }
  }

  async function open() {
    if (box) return;
    app = app || window.PDFViewerApplication;
    box = document.createElement("div");
    box.id = "qsTranslate";
    box.innerHTML =
      "<div class='box' role='dialog' aria-label='Translate Document'>" +
      "<div class='hd'><b>Translate Document</b><button class='b' data-a='close' type='button'>Close</button></div>" +
      "<div class='body'><p>Makes a translated copy of this PDF. Drawings, pictures, tables, markups and takeoff stay " +
      "where they are; the words are replaced in place. Numbers, dimensions and sheet numbers are left as they are.</p>" +
      "<div class='row'><label class='f'><span>From</span><select data-a='from'></select></label>" +
      "<label class='f'><span>Into</span><select data-a='to'></select></label></div>" +
      "<label class='ck'><input type='radio' name='qsTrPages' value='all' checked> All pages</label>" +
      "<label class='ck'><input type='radio' name='qsTrPages' value='this'> This page</label>" +
      "<label class='ck'><input type='radio' name='qsTrPages' value='some'> Pages " +
      "<input type='text' data-a='pages' placeholder='1-5, 8' inputmode='text' aria-label='Pages'></label>" +
      "<label class='ck'><input type='checkbox' data-a='mark' checked> Mark each page as a machine translation</label>" +
      "</div><div class='acts'><button class='b go' data-a='go' type='button'>Translate</button>" +
      "<button class='b' data-a='stop' type='button' hidden>Stop</button></div>" +
      "<div class='msg' role='status'></div><div style='padding:0 14px'><progress hidden></progress></div>" +
      "<div class='foot'>Translated on this device; nothing is uploaded. A machine translation can be wrong: " +
      "check it against the original, which governs.</div></div>";
    document.body.appendChild(box);
    box.querySelector("[data-a=close]").addEventListener("click", close);
    box.querySelector("[data-a=go]").addEventListener("click", run);
    box.querySelector("[data-a=stop]").addEventListener("click", () => {
      stop = true;
      endEngine();                        // ends the batch in hand at once
      say("Stopping…");
    });
    box.querySelector("[data-a=pages]").addEventListener("input", () => {
      box.querySelector("input[name=qsTrPages][value=some]").checked = true;
    });
    const go = box.querySelector("[data-a=go]");
    go.disabled = true;
    try {
      await registry();
    } catch (e) {
      say(e.message, "warn");
      return;
    }
    if (!box) return;
    const from = box.querySelector("[data-a=from]"), to = box.querySelector("[data-a=to]");
    const opt = (c) => "<option value='" + esc(c) + "'>" + esc(reg.languages[c] || c) + "</option>";
    from.innerHTML = langs(0).map(opt).join("");
    to.innerHTML = langs(1).map(opt).join("");
    from.value = "en";
    to.value = reg.pairs["en-es"] ? "es" : (langs(1).find((c) => c !== "en") || "en");
    const fit = () => {
      const r = route(from.value, to.value);
      go.disabled = busy || !r;
      if (!busy) {
        say(r ? (r.length > 1 ? "This goes by way of English, so it is a little less exact." : "")
          : "Pick two different languages.", r ? "" : "warn");
      }
    };
    from.addEventListener("change", fit);
    to.addEventListener("change", fit);
    fit();
  }

  function close() {
    if (busy) { stop = true; endEngine(); }
    if (box) { box.remove(); box = null; }
  }

  // ---- where it is reached --------------------------------------------
  // The >> menu (a computer, an iPad) after Make Searchable, and the
  // phone's More tools (web-phone.js moves the toolbar's button there).
  function addToMenu() {
    const menu = document.getElementById("secondaryToolbarButtonContainer");
    if (!menu || document.getElementById("qsTranslateMenu")) return !!menu;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "qsTranslateMenu";
    b.className = "toolbarButton labeled";
    b.title = "A translated copy of this PDF, the words replaced in place (on this device)";
    const t = document.createElement("span");
    t.textContent = "Translate Document";
    b.appendChild(t);
    b.addEventListener("click", () => {
      const a = window.PDFViewerApplication;
      if (a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close();
      open();
    });
    const props = document.getElementById("documentProperties");
    if (props) props.before(b); else menu.appendChild(b);
    return true;
  }
  async function addButton() {
    let anchor = null;
    for (let i = 0; i < 80 && !anchor; i++) {
      anchor = document.getElementById("qsWebPdf") || (i > 40 && document.getElementById("qsWebEstimate"));
      if (!anchor) await new Promise((res) => setTimeout(res, 100));
    }
    if (!anchor || document.getElementById("qsWebTranslate")) return;
    const b = anchor.cloneNode(false);
    b.id = "qsWebTranslate"; b.textContent = "Translate";
    b.title = "A translated copy of this PDF, the words replaced in place (on this device)";
    b.addEventListener("click", () => open());
    anchor.after(b);
  }

  async function start() {
    app = window.PDFViewerApplication;
    try {
      const r = await fetch(site("version.json"), { cache: "no-store" });
      const feats = r.ok ? await r.json() : {};
      if (!feats.estimate || !feats.translate || !feats.translate.length) return;   // not in this build: no button
    } catch (e) { return; }
    css();
    // after Make Searchable's own row, which is added a moment after load
    setTimeout(addToMenu, 400);
    addButton();
  }

  window.QSTranslate = { open, close, route: (a, b) => route(a, b), icon: ICON };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(() => null).then(() => null)
      .then(() => setTimeout(() => setTimeout(start, 100), 0)).catch((e) => console.error("translate:", e));
  });
})();
