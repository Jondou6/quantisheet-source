// AI on phones and tablets with the person's own Cloud AI key (Dec 22):
// the web build's half of the desktop's Review > AI Connection.
//
// - The >> menu: AI Connection. The person pastes their own Cloud AI API
//   key and picks a model. The key is kept on this device only, encrypted
//   with a key the browser makes and will never hand out (WebCrypto
//   AES-GCM, not extractable, both kept in this site's IndexedDB). Forget
//   Key wipes it.
// - QSAI.ask(req): sends one prompt from this device straight to the
//   Cloud AI with that key (the addresses are in web-extnames.js). Nothing
//   goes through a QuantiSheet server. The prompts are made, and what
//   comes back is checked, by app/fieldai.py and app/askproject.py in the
//   page's own Python, so the AI can reword but never change a number.
// - Used by: Ask the Project (Sum Up with AI), the Daily Log (Clean Up
//   with AI) and New Punch Item Here (Word It with AI).
(function () {
  "use strict";

  const DB = "qs-ai", STORE = "kv";
  let cache = null;            // {model, has} once read

  function X() { return window.QSExt || {}; }
  function app() { return window.PDFViewerApplication; }

  function db() {
    return new Promise((ok, no) => {
      const r = indexedDB.open(DB, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(STORE);
      r.onsuccess = () => ok(r.result);
      r.onerror = () => no(r.error);
    });
  }
  async function get(k) {
    const d = await db();
    return new Promise((ok, no) => {
      const r = d.transaction(STORE).objectStore(STORE).get(k);
      r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
    });
  }
  async function put(k, v) {
    const d = await db();
    return new Promise((ok, no) => {
      const t = d.transaction(STORE, "readwrite");
      if (v === undefined) t.objectStore(STORE).delete(k); else t.objectStore(STORE).put(v, k);
      t.oncomplete = () => ok(); t.onerror = () => no(t.error);
    });
  }

  function canKeep() { return !!(window.crypto && crypto.subtle && window.indexedDB && window.isSecureContext); }

  async function lock() {
    let k = await get("lock");
    if (!k) {
      k = await crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"]);
      await put("lock", k);
    }
    return k;
  }

  async function saveKey(text) {
    const iv = crypto.getRandomValues(new Uint8Array(12));
    const data = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, await lock(), new TextEncoder().encode(text));
    await put("key", { iv, data });
    if (cache) cache.has = true;
  }

  async function readKey() {
    const s = await get("key");
    if (!s) return "";
    try {
      const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv: s.iv }, await lock(), s.data);
      return new TextDecoder().decode(plain);
    } catch (e) { return ""; }
  }

  async function forget() {
    await put("key", undefined);
    if (cache) cache.has = false;
  }

  function models() { return X().CLOUD_AI_MODELS || []; }

  async function state() {
    if (cache) return cache;
    if (!canKeep()) return (cache = { has: false, model: (models()[0] || [""])[0] });
    let model = "";
    try { model = (await get("model")) || ""; } catch (e) { /* first time */ }
    if (!models().some((m) => m[0] === model)) model = (models()[0] || [""])[0];
    let has = false;
    try { has = !!(await get("key")); } catch (e) { /* none */ }
    return (cache = { has, model });
  }

  async function ready() { return (await state()).has; }

  // ---- sending a prompt ------------------------------------------------------------
  class AIError extends Error {}

  async function ask(req, opts) {
    opts = opts || {};
    const st = await state();
    const key = st.has ? await readKey() : "";
    if (!key) throw new AIError("Add your Cloud AI key first: >> menu > AI Connection.");
    if (navigator.onLine === false) throw new AIError("The AI needs a signal. Everything else works without one.");
    const model = opts.model || st.model;
    const body = Object.assign({
      model, max_tokens: req.max_tokens || 2000,
      system: req.system || "", output_config: { effort: "medium" },
      messages: [{ role: "user", content: req.prompt }],
    }, X().cloudAiExtra ? X().cloudAiExtra(model) : {});
    let r;
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), opts.timeout || 120000);
    try {
      r = await fetch(X().CLOUD_AI_URL, { method: "POST", headers: X().cloudAiHeaders(key, model), body: JSON.stringify(body), signal: ctl.signal });
    } catch (e) {
      throw new AIError(ctl.signal.aborted ? "The AI took too long to answer. Try again." :
        "Couldn't reach the AI. Check the signal and try again.");
    } finally { clearTimeout(timer); }
    let j = null;
    try { j = await r.json(); } catch (e) { /* not JSON */ }
    if (!r.ok) {
      const why = (j && j.error && j.error.message) || "";
      if (r.status === 401) throw new AIError("The Cloud AI didn't accept the key. Check it in >> menu > AI Connection.");
      if (r.status === 403) throw new AIError("The key isn't allowed to do that. " + why);
      if (r.status === 404) throw new AIError("That model isn't available to this key. Pick another in AI Connection.");
      if (r.status === 429) throw new AIError("The AI is busy for this key right now (too many requests or the credit ran out). Try again in a minute.");
      if (r.status >= 500) throw new AIError("The AI service is having trouble. Try again in a minute.");
      throw new AIError("The AI said no: " + (why || "error " + r.status));
    }
    if (!j || !Array.isArray(j.content)) throw new AIError("The AI's answer couldn't be read. Try again.");
    if (j.stop_reason === "refusal") throw new AIError("The AI wouldn't answer that one.");
    const text = j.content.filter((b) => b && b.type === "text").map((b) => b.text).join("").trim();
    if (!text) throw new AIError("The AI sent back nothing. Try again.");
    if (j.stop_reason === "max_tokens") throw new AIError("The AI's answer was too long and got cut off. Try again with less text.");
    return text;
  }

  // ---- AI Connection (the >> menu) ----------------------------------------------
  const BTN = "min-height:40px;padding:0 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;font:600 14px system-ui,sans-serif;cursor:pointer;color:#16181d";

  async function panel() {
    let d = document.getElementById("qsAI");
    if (d) d.remove();
    const st = await state();
    d = document.createElement("div");
    d.id = "qsAI";
    d.style.cssText = "position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center";
    d.innerHTML = "<div role='dialog' aria-modal='true' aria-label='AI Connection' style='background:#fff;border-radius:14px;width:min(540px,94vw);max-height:92vh;overflow:auto;padding:18px;font:14px/1.45 system-ui,sans-serif;color:#16181d'>" +
      "<b style='font-size:18px'>AI Connection</b>" +
      "<p style='margin:6px 0 10px;color:#5f6470;font-size:13px'>Use the AI on this device with your own Cloud AI API key (from " + (X().CLOUD_AI_CONSOLE || "the AI's website") +
      "). It cleans up the daily log, words punch items and sums up Ask the Project answers. You pay the AI service for what you use.</p>" +
      "<label for='qsAIKey' style='font-weight:600;display:block'>API key</label>" +
      "<input id='qsAIKey' type='password' autocomplete='off' spellcheck='false' style='width:100%;box-sizing:border-box;min-height:40px;padding:0 10px;border:1px solid #d1d5db;border-radius:8px;font:14px system-ui,sans-serif' placeholder='" +
      (st.has ? "Saved on this device (type to replace)" : "Paste your key") + "'>" +
      "<label for='qsAIModel' style='font-weight:600;display:block;margin-top:10px'>Model</label>" +
      "<select id='qsAIModel' style='width:100%;min-height:40px;border:1px solid #d1d5db;border-radius:8px;font:14px system-ui,sans-serif'>" +
      models().map(([id, what]) => "<option value='" + id + "'" + (id === st.model ? " selected" : "") + ">" + what + "</option>").join("") + "</select>" +
      "<p class='st' style='min-height:20px;margin:10px 0'></p>" +
      "<p style='color:#5f6470;font-size:12px;margin:0 0 12px'>The key is kept only on this device, encrypted, and is sent only to the AI service. " +
      "When you use an AI button, the words it works on (the day's notes, the punch item, or the passages Ask the Project found) go to the AI service " +
      "from this device; nothing goes through QuantiSheet. The AI can reword; it is not allowed to change a number, and QuantiSheet checks.</p>" +
      "<div style='display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap'>" +
      "<button type='button' data-a='forget'>Forget Key</button><button type='button' data-a='test'>Test</button>" +
      "<button type='button' data-a='save'>Save</button><button type='button' data-a='close'>Close</button></div></div>";
    d.querySelectorAll("button").forEach((b) => { b.style.cssText = BTN; });
    d.addEventListener("click", (e) => { if (e.target === d) d.remove(); });
    document.body.appendChild(d);
    const say = (t, bad) => { const s = d.querySelector(".st"); s.textContent = t; s.style.color = bad ? "#b42318" : "#16181d"; };
    const keyIn = d.querySelector("#qsAIKey"), modelIn = d.querySelector("#qsAIModel");
    const fb = d.querySelector("[data-a=forget]");
    fb.hidden = !st.has;
    if (!canKeep()) {
      say("This browser can't keep a key safely (it needs a secure https page).", true);
      d.querySelectorAll("[data-a=save],[data-a=test]").forEach((b) => { b.disabled = true; });
    } else say(st.has ? "✓ A key is saved on this device." : "No key saved yet.");
    d.querySelector("[data-a=close]").onclick = () => d.remove();
    const store = async () => {
      const k = keyIn.value.trim();
      if (k) {
        if (/\s/.test(k) || k.length < 20) { say("That doesn't look like an API key. Paste the whole key.", true); return false; }
        if (X().CLOUD_AI_KEY_START && !k.startsWith(X().CLOUD_AI_KEY_START)) { say("That isn't a Cloud AI key. Paste the key from " + (X().CLOUD_AI_CONSOLE || "the AI's website") + ".", true); return false; }
        await saveKey(k);
        keyIn.value = ""; keyIn.placeholder = "Saved on this device (type to replace)";
      }
      await put("model", modelIn.value);
      cache.model = modelIn.value;
      fb.hidden = !cache.has;
      return true;
    };
    d.querySelector("[data-a=save]").onclick = async () => {
      if (!(await store())) return;
      say(cache.has ? "✓ Saved on this device." : "Model saved. Add a key to use the AI.", !cache.has);
    };
    d.querySelector("[data-a=test]").onclick = async (e) => {
      if (!(await store())) return;
      e.target.disabled = true;
      say("Asking the AI…");
      try {
        const t = await ask({ system: "Reply with exactly: OK", prompt: "Say OK.", max_tokens: 400 }, { timeout: 45000 });
        say(/ok/i.test(t) ? "✓ The AI answered. You're set." : "The AI answered, so the key works.");
      } catch (err) { say(err.message, true); }
      e.target.disabled = false;
    };
    fb.onclick = async () => { await forget(); fb.hidden = true; keyIn.placeholder = "Paste your key"; say("The key is gone from this device."); };
    return d;
  }

  function menuItem() {
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (!sec || document.getElementById("qsAIMenuBtn")) return;
    const m = document.createElement("button");
    m.id = "qsAIMenuBtn"; m.type = "button"; m.className = "toolbarButton labeled";
    m.innerHTML = "<span>AI Connection</span>"; m.title = "Use the AI with your own Cloud AI key";
    m.addEventListener("click", () => { const a = app(); if (a && a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close(); panel(); });
    sec.appendChild(m);
  }

  // A button's own run: the prompt from Python, the AI, then Python's check.
  // `py(name, args)` is the caller's own way to reach the page's Python.
  async function run(py, prompt, check, args, say) {
    if (!(await ready())) {
      say && say("Add your Cloud AI key first: >> menu > AI Connection.", true);
      panel();
      return null;
    }
    say && say("Getting ready…");
    const req = await py(prompt, args);
    say && say("Asking the AI…");
    const text = await ask(req);
    say && say("Checking the AI's wording…");
    return py(check, Object.assign({}, args, { text }));
  }

  new MutationObserver(() => menuItem()).observe(document.documentElement, { childList: true, subtree: true });
  window.QSAI = { ready, ask, panel, run, forget, AIError, _state: () => cache, _reset: () => { cache = null; } };
})();
