// QuantiSheet on the web - works offline (Dec 22). Registers the service
// worker (sw.js, beside index.html) that keeps the app on this device, so
// a job site with no signal still opens a PDF, takes off, pins punch items
// and writes the daily log. Everything the app does with a PDF already
// happens on the device, so there is nothing to queue: Save PDF works the
// same with no signal.
//
//   First screen, beside the source code link: "Opens with no signal" /
//   "Works with no signal", and Get Ready for Offline keeps the Python
//   engine (estimates, punch list, daily log, reports) now instead of the
//   first time it's used.
//   The >> menu: Offline Use.
//   A new version: switched at once when no PDF is open; with one open, a
//   bar offers Reload (save the PDF first) or Later.
(function () {
  "use strict";
  const sw = navigator.serviceWorker;
  const ok = !!(sw && window.isSecureContext && /^https?:$/.test(location.protocol));
  let reg = null, info = null, reloading = false;
  // a page that opened with no service worker yet (the first visit) is
  // taken over by the first one (clients.claim): no reload for that
  let hadOne = !!(ok && sw.controller);

  function app() { return window.PDFViewerApplication; }
  function pdfOpen() { const a = app(); return !!(a && a.pdfDocument); }
  function root() { return new URL("../../", document.baseURI); }

  function ask(msg) {
    return new Promise((res) => {
      const w = reg && (reg.active || reg.waiting || reg.installing);
      if (!w) return res(null);
      const ch = new MessageChannel();
      ch.port1.onmessage = (e) => { if (msg.onMsg && e.data && e.data.type === "progress") msg.onMsg(e.data); else res(e.data); };
      w.postMessage({ type: msg.type }, [ch.port2]);
      setTimeout(() => res(null), msg.type === "getReady" ? 15 * 60000 : 5000);
    });
  }

  async function readyInfo() {
    if (!info) {
      try { info = await (await fetch(new URL("version.json", root()).href)).json(); } catch (e) { info = {}; }
    }
    return info;
  }

  function mb(n) { return n >= 10 ? Math.round(n) + " MB" : (Math.round(n * 10) / 10) + " MB"; }

  // one short row on the first screen, beside the source code link (the
  // first screen is full on a laptop: a taller row would push the top of
  // it under the toolbar)
  async function line() {
    const el = document.getElementById("qsOfflineLine");
    if (!el) return;
    const t = el.querySelector(".t"), b = el.querySelector("button");
    if (!ok) { el.querySelector(".t").remove(); b.remove(); return; }
    const s = await ask({ type: "status" });
    const v = await readyInfo(), size = (v.offline || {}).ready_mb;
    if (!s || s.shell < s.shellAll) { t.textContent = "Getting ready to work with no signal…"; b.hidden = true; return; }
    if (s.ready >= s.readyAll) {
      t.textContent = "✓ Works with no signal";
      t.title = "QuantiSheet and its engine are kept on this device: it opens and works with no signal.";
      b.hidden = true;
    } else {
      t.textContent = "✓ Opens with no signal";
      t.title = "QuantiSheet is kept on this device. The engine (estimates, punch list, daily log, reports) is kept the first time it's used, or now with Get Ready for Offline.";
      b.hidden = false; b.textContent = "Get Ready for Offline" + (size ? " (" + mb(size) + ")" : "");
    }
  }

  async function getReady(say) {
    say = say || (() => null);
    say("Keeping the engine on this device…");
    const r = await ask({ type: "getReady", onMsg: (p) => say("Keeping the engine… " + p.done + " of " + p.all) });
    if (!r) { say("That didn't finish. Try again with a signal."); return r; }
    say(r.failed ? r.failed + " file(s) didn't come. Try again with a signal." : "Ready: QuantiSheet works with no signal on this device, the engine too.");
    line();
    return r;
  }

  function welcomeLine() {
    const box = document.getElementById("qsWelcome");
    if (!box || document.getElementById("qsOfflineLine") || !ok) return;
    const src = document.getElementById("qsWelcomeSource");
    if (!src || src.parentNode !== box) return;
    const el = document.createElement("div");
    el.id = "qsOfflineLine";
    el.style.cssText = "display:flex;flex-wrap:wrap;gap:4px 10px;align-items:center;justify-content:center;color:#4d5f5c;font-size:13px";
    el.innerHTML = "<span class='t'></span><button type='button' hidden style='min-height:32px;padding:0 10px;border:1px solid #0e6a60;border-radius:8px;" +
      "background:#fff;color:#0e6a60;font:600 12.5px system-ui,sans-serif;cursor:pointer'></button>";
    const b = el.querySelector("button");
    b.onclick = async () => { b.disabled = true; await getReady((m) => { el.querySelector(".t").textContent = m; }); b.disabled = false; };
    box.insertBefore(el, src);
    el.appendChild(src);
    line();
  }

  // ---- Offline Use (the >> menu) -------------------------------------------
  async function panel() {
    let d = document.getElementById("qsOffline");
    if (d) d.remove();
    d = document.createElement("div");
    d.id = "qsOffline";
    d.style.cssText = "position:fixed;inset:0;z-index:200000;background:rgba(15,23,22,.5);display:flex;align-items:center;justify-content:center";
    d.innerHTML = "<div role='dialog' aria-modal='true' style='background:#fff;border-radius:14px;width:min(520px,94vw);padding:18px;font:14px/1.45 system-ui,sans-serif;color:#16181d'>" +
      "<b style='font-size:18px'>Offline Use</b><p class='st'>Reading…</p>" +
      "<p style='color:#5f6470;font-size:13px'>Once it's kept, QuantiSheet opens on this device with no signal: open a PDF, take off, pin punch items, " +
      "write the daily log and Save PDF. Team Chat, the aerial photo and Review with others need a signal.</p>" +
      "<div style='display:flex;gap:8px;justify-content:flex-end;flex-wrap:wrap'><button type='button' data-a='ready'>Get Ready for Offline</button>" +
      "<button type='button' data-a='close'>Close</button></div></div>";
    d.querySelectorAll("button").forEach((b) => { b.style.cssText = "min-height:40px;padding:0 14px;border:1px solid #d1d5db;border-radius:8px;background:#fff;font:600 14px system-ui,sans-serif;cursor:pointer"; });
    d.addEventListener("click", (e) => { if (e.target === d) d.remove(); });
    document.body.appendChild(d);
    const st = d.querySelector(".st"), rb = d.querySelector("[data-a=ready]");
    d.querySelector("[data-a=close]").onclick = () => d.remove();
    if (!ok) { st.textContent = "This browser can't keep QuantiSheet for offline use (it needs a secure https page)."; rb.hidden = true; return d; }
    const s = await ask({ type: "status" });
    const v = await readyInfo(), size = (v.offline || {}).ready_mb;
    if (!s) st.textContent = "Getting QuantiSheet ready to work with no signal. Open this again in a moment.";
    else {
      st.textContent = (s.shell >= s.shellAll ? "✓ The app is kept on this device (" + s.version + ")." : "The app is still being kept (" + s.shell + " of " + s.shellAll + " files).") + " " +
        (s.ready >= s.readyAll ? "✓ The engine is kept too." : "The engine: " + s.ready + " of " + s.readyAll + " files kept" + (size ? " (all of it is about " + mb(size) + ")" : "") + ".");
      rb.hidden = s.ready >= s.readyAll;
    }
    rb.onclick = async () => { rb.disabled = true; await getReady((m) => { st.textContent = m; }); rb.disabled = false; };
    return d;
  }

  function menuItem() {
    const sec = document.getElementById("secondaryToolbarButtonContainer");
    if (!sec || document.getElementById("qsOfflineMenuBtn") || !ok) return;
    const m = document.createElement("button");
    m.id = "qsOfflineMenuBtn"; m.type = "button"; m.className = "toolbarButton labeled";
    m.innerHTML = "<span>Offline Use</span>"; m.title = "Keep QuantiSheet on this device to work with no signal";
    m.addEventListener("click", () => { const a = app(); if (a && a.secondaryToolbar && a.secondaryToolbar.close) a.secondaryToolbar.close(); panel(); });
    sec.appendChild(m);
  }

  // ---- a new version ------------------------------------------------------------
  function bar(w) {
    if (document.getElementById("qsUpdateBar")) return;
    const b = document.createElement("div");
    b.id = "qsUpdateBar";
    b.style.cssText = "position:fixed;left:50%;top:60px;transform:translateX(-50%);z-index:199600;background:#16181d;color:#fff;border-radius:12px;" +
      "padding:10px 12px;display:flex;gap:10px;align-items:center;flex-wrap:wrap;max-width:94vw;font:14px system-ui,sans-serif;box-shadow:0 8px 24px rgba(0,0,0,.3)";
    b.innerHTML = "<span>A new version of QuantiSheet is ready. Save your PDF, then Reload.</span>" +
      "<button type='button' data-a='go'>Reload</button><button type='button' data-a='later'>Later</button>";
    b.querySelectorAll("button").forEach((x) => { x.style.cssText = "min-height:36px;padding:0 12px;border:none;border-radius:8px;font:600 13px system-ui,sans-serif;cursor:pointer"; });
    b.querySelector("[data-a=go]").onclick = () => w.postMessage({ type: "skipWaiting" });
    b.querySelector("[data-a=later]").onclick = () => b.remove();
    document.body.appendChild(b);
  }

  function waiting(w) {
    if (!w || !sw.controller) return;          // the first install: nothing to switch
    if (!pdfOpen()) w.postMessage({ type: "skipWaiting" });
    else bar(w);
  }

  async function start() {
    if (!ok) return;
    const r = root();
    try { reg = await sw.register(new URL("sw.js", r).href, { scope: r.pathname }); }
    catch (e) { console.warn("offline: not kept", e); return; }
    sw.addEventListener("controllerchange", () => {
      if (!hadOne) { hadOne = true; return; }
      if (reloading || !sw.controller) return;
      reloading = true;
      location.reload();
    });
    if (reg.waiting) waiting(reg.waiting);
    reg.addEventListener("updatefound", () => {
      const w = reg.installing;
      if (!w) return;
      w.addEventListener("statechange", () => {
        if (w.state === "installed") waiting(w);
        if (w.state === "activated") line();
      });
    });
    await sw.ready;
    line();
    // a long day open: look for a new version now and then
    setInterval(() => { if (navigator.onLine) reg.update().catch(() => null); }, 60 * 60000);
  }

  new MutationObserver(() => { welcomeLine(); menuItem(); }).observe(document.documentElement, { childList: true, subtree: true });
  window.addEventListener("offline", () => {
    if (!sw || !sw.controller) return;
    const n = document.createElement("div");
    n.style.cssText = "position:fixed;left:50%;top:76px;transform:translateX(-50%);z-index:199000;background:#0e6a60;color:#fff;border-radius:999px;" +
      "padding:8px 16px;font:600 14px system-ui,sans-serif;max-width:94vw";
    n.textContent = "No signal. QuantiSheet keeps working on this device; Save PDF as usual.";
    document.body.appendChild(n);
    setTimeout(() => n.remove(), 5000);
  });
  window.QSOffline = { panel, getReady, status: () => ask({ type: "status" }), supported: ok };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
