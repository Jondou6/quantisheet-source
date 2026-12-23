// QuantiSheet on the web - works offline (Dec 22). The service worker for
// /app/: the app itself (its page, scripts, PDF.js and word lists) is kept
// on the device the first time it opens, so a job site with no signal
// still opens a PDF, takes off, pins punch items and writes the daily log.
// The Python engine (Pyodide and QuantiSheet's own code) is kept the first
// time it loads, or at once with Get Ready for Offline (web-offline.js).
//
// Each build stamps its own version below (tools/build_web_app.py), so a
// new build is a new cache: the old one stays in use until the page says
// to switch (Reload in the New version bar, or at once when no PDF is
// open), and every file a page uses comes from one build. Nothing here
// sends anything anywhere: other sites (Team Chat, the aerial photo, error
// reports) are never touched.
"use strict";
const VERSION = "__VERSION__";
const SHELL = __SHELL__;
const READY = __READY__;
const CACHE = "qs-app-" + VERSION;
const SCOPE = new URL(self.registration.scope);
const url = (p) => new URL(p, SCOPE).href;

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL.map((p) => new Request(url(p), { cache: "reload" })))));
});

self.addEventListener("activate", (e) => {
  e.waitUntil((async () => {
    for (const k of await caches.keys()) {
      if (k.startsWith("qs-app-") && k !== CACHE) await caches.delete(k);
    }
    await self.clients.claim();
  })());
});

function mine(req) {
  if (req.method !== "GET" || req.headers.has("range")) return false;
  const u = new URL(req.url);
  return u.origin === SCOPE.origin && u.pathname.startsWith(SCOPE.pathname);
}

async function answer(req) {
  const c = await caches.open(CACHE);
  const u = new URL(req.url);
  u.search = ""; u.hash = "";
  // the page itself: /app/, /app/index.html, /app/?file=...
  const page = req.mode === "navigate" && (u.pathname === SCOPE.pathname || u.pathname === SCOPE.pathname + "index.html");
  const key = page ? url("index.html") : u.href;
  const hit = await c.match(key);
  if (hit) return hit;
  try {
    const res = await fetch(req);
    if (res.ok && res.type === "basic") await c.put(key, res.clone());
    return res;
  } catch (err) {
    if (req.mode === "navigate") {
      const home = await c.match(url("index.html"));
      if (home) return home;
    }
    throw err;
  }
}

self.addEventListener("fetch", (e) => {
  if (mine(e.request)) e.respondWith(answer(e.request));
});

async function status() {
  const c = await caches.open(CACHE);
  const have = new Set((await c.keys()).map((r) => r.url));
  const n = (list) => list.filter((p) => have.has(url(p))).length;
  return { version: VERSION, shell: n(SHELL), shellAll: SHELL.length, ready: n(READY), readyAll: READY.length };
}

self.addEventListener("message", (e) => {
  const d = e.data || {}, port = e.ports && e.ports[0];
  const reply = (m) => { if (port) port.postMessage(m); };
  if (d.type === "skipWaiting") { self.skipWaiting(); return; }
  if (d.type === "status") { e.waitUntil(status().then(reply)); return; }
  if (d.type === "getReady") {
    // the engine and the rest, one file at a time, telling the page how far
    e.waitUntil((async () => {
      const c = await caches.open(CACHE);
      let done = 0, failed = 0;
      for (const p of READY) {
        const k = url(p);
        if (!(await c.match(k))) {
          try {
            const res = await fetch(k, { cache: "no-cache" });
            if (res.ok) await c.put(k, res); else failed++;
          } catch (err) { failed++; }
        }
        done++;
        reply({ type: "progress", done, all: READY.length, failed });
      }
      reply(Object.assign({ type: "done", failed }, await status()));
    })());
  }
});
