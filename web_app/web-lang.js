// QuantiSheet on the web - the screens in Spanish (Dec 21, the Dec 15
// feature list's Spanish screens) and French (Dec 22, for Canada), on a
// computer, an iPad, an iPhone and Android. The same word lists as the
// desktop (app/data/lang/es.json and fr.json, copied to lang/ by
// tools/build_web_app.py; app/uilang.py reads them on Windows, Mac and
// Linux).
//
//   Language: the phone's More tools sheet, the iPad's and computer's >>
//   menu, and the first screen - Same as this device (the default),
//   English, Español or Français. Kept on this device (localStorage
//   qsLang).
//
// Nothing in the other scripts is rewritten: a phrase the page shows (a
// button, a heading, a tool tip, a box's hint) is looked up in the list
// as it appears and the Spanish or French put in its place; a phrase not
// in the list stays English. The PDF itself - its words, its text layer,
// its form fields and what the person types - is never touched. PDF.js's
// own buttons use its Spanish or French file (pdfjs/web/locale/es-ES and
// fr, Mozilla's).
(function () {
  "use strict";
  const KEY = "qsLang";
  const SKIP = ".textLayer,.annotationLayer,.annotationEditorLayer,script,style,textarea,[contenteditable],.qsNoTr,.qsLangPick";
  const ATTRS = ["title", "placeholder", "aria-label"];
  const CODES = ["es", "fr"];          // the languages with a word list
  const LOCALE = { es: "es-ES", fr: "fr", en: "en-US" };   // PDF.js's files
  let words = null, lower = null, pats = [], on = false, cur = "en";
  const lists = {};                    // code -> {words, lower, pats}
  const orig = new WeakMap();          // node -> {en, es} (es: the words shown)
  const done = [];                     // WeakRefs to what was changed (to change back)
  const hits = new WeakMap();          // a node changed too often: left alone

  function choice() {
    try { const v = localStorage.getItem(KEY); return v === "en" || CODES.includes(v) ? v : "auto"; } catch (e) { return "auto"; }
  }
  function device() { const d = String(navigator.language || "en").slice(0, 2).toLowerCase(); return CODES.includes(d) ? d : "en"; }
  function lang() { const c = choice(); return c === "auto" ? device() : c; }

  // ---- the look-up: the same rules as app/uilang.py's tr() ---------------------------
  const TAIL = /(\s*(?:…|\.\.\.|:))$/;
  const KEYS = /^(.*?)(\s+\([^()]{1,30}\))$/;
  function exact(s) {
    if (Object.prototype.hasOwnProperty.call(words, s)) return words[s];
    const l = s.toLowerCase();
    return Object.prototype.hasOwnProperty.call(lower, l) ? lower[l] : null;
  }
  function look(core) {
    let got = exact(core);
    if (got != null) return got;
    let m = TAIL.exec(core);
    if (m) { got = exact(core.slice(0, m.index).trim()); if (got != null) return got + (cur === "fr" && m[1] === ":" ? " :" : m[1]); }
    const c = core.indexOf(": ");
    if (c > 0) {
      const a = exact(core.slice(0, c)), b = look(core.slice(c + 2));
      if (a != null && b != null) return a + (cur === "fr" ? " : " : ": ") + b;
    }
    m = KEYS.exec(core);
    if (m) { got = look(m[1]); if (got != null) return got + m[2]; }
    for (const [rx, rep] of pats) {
      const mm = rx.exec(core);
      if (mm) {
        return rep.replace(/\$(\d)/g, (_x, i) => {
          const g = mm[+i] || "";
          const inner = /[A-Za-z]{2}/.test(g) ? look(g) : null;
          return inner != null ? inner : g;
        });
      }
    }
    return null;
  }
  function t(text) {
    if (!on || !words || typeof text !== "string") return text;
    const core = text.trim();
    if (!core || core.length > 400 || !/[A-Za-z]/.test(core)) return text;
    // an icon in front ("📷 Take photo") stays in front
    let head = "", got = look(core);
    const sym = /^[^\p{L}\p{N}("'“$]+/u.exec(core);
    if (got == null && sym) { head = sym[0]; got = look(core.slice(head.length)); }
    if (got == null) return text;
    const lead = text.slice(0, text.length - text.trimStart().length) + head;
    const trail = text.slice(text.trimEnd().length);
    return lead + got + trail;
  }

  // the phone's bottom bar has a sixth of the width under each icon: a
  // shorter name there (the full name is in the tool tip and the sheets)
  const SHORT = {
    es: { "Save PDF": "Guardar", "Fill & Sign": "Firmar", "More tools": "Más", "More": "Más" },
    fr: { "Save PDF": "Enregistrer", "Fill & Sign": "Signer", "More tools": "Plus", "More": "Plus" }
  };
  function short(node) {
    const b = node.parentElement && node.parentElement.closest("#qsBottomBar>button,#qsEditBar>button");
    const m = b && SHORT[cur];
    if (!m || !words) return null;
    // the English name, or the full translated one (the bar's script can
    // copy a name that is already translated)
    const key = node.data.trim();
    for (const [en, sh] of Object.entries(m)) if (key === en || key === exact(en)) return sh;
    return null;
  }

  // ---- what shows on the page --------------------------------------------------------
  function skip(el) { return !el || (el.closest && el.closest(SKIP)); }
  function busy(node) {
    // a script that puts its English back every time the Spanish goes in
    // would loop with us: after 20 changes in a second, leave it English
    const now = Date.now(), h = hits.get(node) || { n: 0, at: now };
    if (now - h.at > 1000) { h.n = 0; h.at = now; }
    h.n++; hits.set(node, h);
    return h.n > 20;
  }
  function doText(node) {
    const p = node.parentElement;
    if (skip(p)) return;
    if (p.tagName === "OPTION" && !p.hasAttribute("value")) return;   // its words are its value
    const was = orig.get(node);
    if (was && node.data === was.es) return;
    const sh = on && short(node);
    const es = sh || t(node.data);
    if (es === node.data || busy(node)) return;
    // (a translated name the bar copied and we shortened: its English is
    // the English of the full name)
    const en = sh ? (Object.keys(words).find((k) => words[k] === node.data.trim()) || node.data) : node.data;
    orig.set(node, { en, es });
    done.push(new WeakRef(node));
    node.data = es;
  }
  function doAttrs(el) {
    if (skip(el)) return;
    for (const a of ATTRS) {
      const v = el.getAttribute(a);
      if (!v) continue;
      const k = "qsEn_" + a.replace("-", "_");
      if (el.dataset[k + "Es"] === v) continue;
      const es = t(v);
      if (es === v) continue;
      el.dataset[k] = v; el.dataset[k + "Es"] = es;
      done.push(new WeakRef(el));
      el.setAttribute(a, es);
    }
    if (el.tagName === "INPUT" && (el.type === "button" || el.type === "submit") && el.value) {
      const es = t(el.value);
      if (es !== el.value) { el.dataset.qsEnValue = el.value; el.value = es; done.push(new WeakRef(el)); }
    }
  }
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { doText(root); return; }
    if (root.nodeType !== 1 || skip(root)) return;
    doAttrs(root);
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
      acceptNode: (n) => (n.nodeType === 1 && skip(n)) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
    });
    let n;
    while ((n = w.nextNode())) { if (n.nodeType === 3) doText(n); else doAttrs(n); }
  }
  let mo = null;
  function watch() {
    if (mo) return;
    mo = new MutationObserver((list) => {
      for (const m of list) {
        if (m.type === "childList") m.addedNodes.forEach(walk);
        else if (m.type === "characterData") doText(m.target);
        else if (m.type === "attributes") doAttrs(m.target);
      }
    });
    mo.observe(document.documentElement, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTRS });
    walk(document.body);
  }
  // back to English without starting again (the PDF stays open)
  function undo() {
    if (mo) { mo.disconnect(); mo = null; }
    for (const r of done.splice(0)) {
      const n = r.deref();
      if (!n) continue;
      if (n.nodeType === 3) { const o = orig.get(n); if (o && n.data === o.es) n.data = o.en; orig.delete(n); continue; }
      for (const a of ATTRS) {
        const k = "qsEn_" + a.replace("-", "_");
        if (n.dataset && n.dataset[k] != null) {
          if (n.getAttribute(a) === n.dataset[k + "Es"]) n.setAttribute(a, n.dataset[k]);
          delete n.dataset[k]; delete n.dataset[k + "Es"];
        }
      }
      if (n.dataset && n.dataset.qsEnValue != null) { n.value = n.dataset.qsEnValue; delete n.dataset.qsEnValue; }
    }
    // words another script copied on (the phone's buttons keep their
    // name to put back later): back by the list, Spanish/French -> English
    if (!words) return;
    const back = {};
    for (const k of Object.keys(words)) { const v = words[k].toLowerCase(); if (!(v in back)) back[v] = k; }
    const en = (x) => { const c = x.trim(); const k = back[c.toLowerCase()]; return k == null ? x : x.slice(0, x.indexOf(c)) + k + x.slice(x.indexOf(c) + c.length); };
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
      acceptNode: (n) => (n.nodeType === 1 && skip(n)) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT
    });
    let n;
    while ((n = w.nextNode())) {
      if (n.nodeType === 3) { const e = en(n.data); if (e !== n.data) n.data = e; continue; }
      for (const a of ATTRS) { const v = n.getAttribute(a); if (v) { const e = en(v); if (e !== v) n.setAttribute(a, e); } }
      for (const k of ["qsLabel", "qsShort"]) { const v = n.dataset[k]; if (v) { const e = en(v); if (e !== v) n.dataset[k] = e; } }
    }
  }
  // the English a translated element said (for the scripts that find a
  // button by its words)
  function english(el) {
    if (!el) return "";
    const n = el.firstChild && el.childNodes.length === 1 && el.firstChild.nodeType === 3 ? el.firstChild : null;
    const o = n && orig.get(n);
    return o && n.data === o.es ? o.en : el.textContent;
  }

  async function load(code) {
    if (!lists[code]) {
      try {
        const r = await fetch("../../lang/" + code + ".json", { cache: "no-cache" });
        if (!r.ok) throw new Error(r.status);
        const j = await r.json();
        // commands first, so a translated word leads back to its command
        const w = Object.assign({}, j.strings || {});
        for (const [k, v] of Object.entries(j.phrases || {})) if (!(k in w)) w[k] = v;
        const lo = {};
        for (const k of Object.keys(w)) lo[k.toLowerCase()] = w[k];
        const ps = (j.patterns || []).map(([p, rep]) => { try { return [new RegExp("^(?:" + p + ")$"), rep]; } catch (e) { return null; } }).filter(Boolean);
        lists[code] = { words: w, lower: lo, pats: ps };
      } catch (e) { console.error(code + " words not loaded:", e); return false; }
    }
    ({ words, lower, pats } = lists[code]);
    return true;
  }
  async function start() {
    const code = lang();
    if (!CODES.includes(code)) return;
    if (!(await load(code))) return;
    on = true; cur = code;
    document.documentElement.lang = code;
    watch();
  }
  async function set(code) {
    try { localStorage.setItem(KEY, code === "en" || CODES.includes(code) ? code : "auto"); } catch (e) { /* none */ }
    const want = lang();
    if (on && want !== cur) { on = false; undo(); cur = "en"; document.documentElement.lang = "en"; }
    if (CODES.includes(want) && !on) await start();
    syncPickers();
    document.dispatchEvent(new CustomEvent("qslang", { detail: { lang: lang() } }));
  }

  // ---- the picker: the first screen, the >> menu and the phone's More tools ------------
  // (the picker itself is left out of the translating: its name is in
  // each language, so someone who reads only one finds it)
  const NAMES = [["auto", "Same as this device"], ["en", "English"], ["es", "Español"], ["fr", "Français"]];
  const AUTO = { es: "Igual que este dispositivo", fr: "Comme cet appareil" };
  const PICK = "Language (Idioma, Langue)";
  function autoName() { return AUTO[lang()] || NAMES[0][1]; }
  function syncPickers() {
    document.querySelectorAll(".qsLangSel").forEach((s) => {
      s.value = choice();
      if (s.options[0]) s.options[0].textContent = autoName();
    });
  }
  function picker(id) {
    const wrap = document.createElement("label");
    wrap.id = id; wrap.className = "qsLangPick";
    const sp = document.createElement("span");
    sp.textContent = PICK;
    const sel = document.createElement("select");
    sel.className = "qsLangSel";
    sel.setAttribute("aria-label", PICK);
    for (const [v, n] of NAMES) { const o = document.createElement("option"); o.value = v; o.textContent = n; sel.appendChild(o); }
    sel.value = choice();
    sel.options[0].textContent = autoName();
    sel.addEventListener("change", () => set(sel.value));
    sel.addEventListener("click", (e) => e.stopPropagation());
    wrap.addEventListener("click", (e) => e.stopPropagation());
    wrap.append(sp, sel);
    return wrap;
  }
  function css() {
    const s = document.createElement("style");
    s.textContent = ".qsLangPick{display:flex;align-items:center;gap:8px;font:13px system-ui,-apple-system,'Segoe UI',sans-serif;padding:6px 10px;color:inherit}" +
      ".qsLangPick select{font:14px system-ui,sans-serif;border:1px solid #c9ccd3;border-radius:8px;padding:4px 6px;background:#fff;color:#16181d}" +
      "#qsWelcome .qsLangPick{justify-content:center;margin-top:6px;color:#5f6470}" +
      "#qsToolSheet .qsLangPick{padding:12px 14px;border-top:1px solid rgba(0,0,0,.08)}";
    document.head.appendChild(s);
  }
  function placePickers() {
    const wel = document.getElementById("qsWelcome");
    if (wel && !document.getElementById("qsLangWelcome")) wel.appendChild(picker("qsLangWelcome"));
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (sec && !document.getElementById("qsLangMenu")) sec.appendChild(picker("qsLangMenu"));
    const sheet = document.querySelector("#qsToolSheet .sheet");
    if (sheet && !document.getElementById("qsLangPhone")) sheet.appendChild(picker("qsLangPhone"));
  }

  window.QSLang = { lang, choice, set, t, english, words: () => words };
  // PDF.js's own words: its Spanish or French file, or English
  document.addEventListener("webviewerloaded", () => {
    try {
      const o = window.PDFViewerApplicationOptions;
      if (o) o.set("localeProperties", { lang: LOCALE[lang()] || "en-US" });
    } catch (e) { console.error("lang:", e); }
    window.PDFViewerApplication.initializedPromise.then(() => {
      css();
      placePickers();
      // the first screen and the phone's sheet are made a little later
      let n = 0;
      const tick = setInterval(() => { placePickers(); if (++n > 40) clearInterval(tick); }, 250);
      new MutationObserver(placePickers).observe(document.body, { childList: true });
    }).catch((e) => console.error("lang:", e));
  });
  start();
})();
