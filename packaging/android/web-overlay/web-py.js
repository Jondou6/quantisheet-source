// QuantiSheet on the web - the desktop's own Python in the browser (web
// stage W3). Pyodide (Python 3.13 built for WebAssembly) and PyMuPDF are
// loaded from this site the first time Estimate is opened - about 25 MB,
// then kept by the browser - and the desktop's estimating code
// (app/webapi.py) runs on the job PDF, here, on this device. Nothing is
// sent anywhere: the files come from this same site, the job never
// leaves the page.
(function () {
  "use strict";
  let loading = null, done = false;
  let keep = () => Promise.resolve();   // saves the per-user folder
  const BASE = new URL("../../", document.baseURI || location.href);
  const WHEELS = ["et_xmlfile-2.0.0-py3-none-any.whl", "openpyxl-3.1.5-py2.py3-none-any.whl"];

  function addScript(src) {
    return new Promise((res, rej) => {
      const s = document.createElement("script");
      s.src = src;
      s.onload = res;
      s.onerror = () => rej(new Error("couldn't load " + src));
      document.head.appendChild(s);
    });
  }

  // progress(text) is told what is happening
  async function load(progress) {
    const say = progress || (() => {});
    const idx = new URL("pyodide/", BASE).href;
    let feats = {};
    try { feats = await (await fetch(new URL("version.json", BASE).href, { cache: "no-store" })).json(); } catch (e) { /* none */ }
    if (!feats.estimate) throw new Error("Estimate isn't in this build of the web version yet.");
    say("Loading the estimating engine (first time only, about 25 MB)…");
    if (!window.loadPyodide) await addScript(idx + "pyodide.js");
    const py = await window.loadPyodide({ indexURL: idx });
    say("Loading the PDF reader…");
    const pkgs = ["micropip", "pymupdf"];
    for (const p of feats.packages || []) if (!pkgs.includes(p)) pkgs.push(p);
    await py.loadPackage(pkgs);
    say("Loading the Excel writer…");
    const mp = py.pyimport("micropip");
    for (const w of WHEELS) {
      const b = new Uint8Array(await (await fetch(idx + w)).arrayBuffer());
      py.FS.writeFile("/tmp/" + w, b);
      await mp.install.callKwargs("emfs:/tmp/" + w, { deps: false });
    }
    say("Loading QuantiSheet's estimating…");
    const zip = await (await fetch(new URL("py/app.zip", BASE).href)).arrayBuffer();
    py.FS.mkdirTree("/qs");
    py.unpackArchive(zip, "zip", { extractDir: "/qs" });
    py.FS.mkdirTree("/job");
    // the desktop's per-user folder (~/.quantisheet: your assemblies, cost
    // books, company details, labor rates) kept in this browser's own
    // storage, so it's there next visit - never uploaded
    try {
      const home = "/home/pyodide/.quantisheet";
      py.FS.mkdirTree(home);
      py.FS.mount(py.FS.filesystems.IDBFS, {}, home);
      await new Promise((res) => py.FS.syncfs(true, () => res()));
      // one save at a time; a change during a save gets one more after it
      let running = null, again = false;
      const sync = () => new Promise((res) => py.FS.syncfs(false, () => res()));
      keep = () => {
        if (running) { again = true; return running; }
        running = sync().then(function next() {
          if (again) { again = false; return sync().then(next); }
          return null;
        }).finally(() => { running = null; });
        return running;
      };
    } catch (e) { console.warn("settings kept for this visit only:", e); }
    await py.runPythonAsync("import sys\nsys.path.insert(0, '/qs')\nfrom app import webapi\n");
    say("");
    return py;
  }

  // everyone waiting hears the progress, also when the engine started
  // loading in the background before they asked (warm, below)
  const hear = new Set();
  let said = "";
  function tellAll(t) { said = t || ""; for (const f of hear) { try { f(said); } catch (e) { /* theirs */ } } }
  function ready(progress) {
    if (progress) {
      hear.add(progress);
      if (loading && said) progress(said);
    }
    if (!loading) {
      done = false;
      loading = load(tellAll).then((py) => { done = true; return py; }, (e) => { loading = null; throw e; });
    }
    if (progress) loading.then(() => hear.delete(progress), () => hear.delete(progress));
    return loading;
  }

  // Calculators and Estimate were slow the first time (chief's buyer
  // test, Dec 16): the engine loads then. Now it starts loading on its
  // own once a PDF is open and the page is quiet (not on a phone), or as soon as a finger
  // or the mouse comes to one of those buttons, so it's usually ready by
  // the first click. Not on a connection that saves data, is slow or is
  // a phone's mobile data (about 25 MB): there it still loads on the
  // first click, as before.
  const WARM_BUTTONS = "#qsWebEstimate,#qsWebCalc,#qsWebBid,#qsWebService";
  function roomy() {
    const c = navigator.connection;
    if (!c) return true;
    if (c.saveData) return false;
    if (c.type === "cellular") return false;
    return !/(^|-)(2g|3g)$/.test(c.effectiveType || "");
  }
  let warmed = false;
  function warm(why) {
    if (warmed || loading || !roomy()) return;
    warmed = true;
    ready().catch((e) => { warmed = false; console.warn("engine warm-up (" + why + "):", e && e.message); });
  }
  function warmLater() {
    // a phone keeps its memory for the drawing: there it waits for a tap
    if (window.matchMedia && matchMedia("(max-width: 699px)").matches) return;
    const go = () => warm("idle");
    setTimeout(() => (window.requestIdleCallback ? requestIdleCallback(go, { timeout: 8000 }) : go()), 4000);
  }
  document.addEventListener("pointerover", (e) => {
    if (e.target && e.target.closest && e.target.closest(WARM_BUTTONS)) warm("button");
  }, true);
  document.addEventListener("pointerdown", (e) => {
    if (e.target && e.target.closest && e.target.closest(WARM_BUTTONS)) warm("button");
  }, true);
  document.addEventListener("webviewerloaded", () => {
    const a = window.PDFViewerApplication;
    if (a && a.initializedPromise) {
      a.initializedPromise.then(() => a.eventBus.on("documentloaded", warmLater)).catch(() => null);
    }
  });

  // name, args (object). Files: write `files` {path: bytes} first; the
  // answer's files are read back by readFile.
  async function call(name, args, files) {
    const py = await ready();
    for (const [p, b] of Object.entries(files || {})) py.FS.writeFile(p, b);
    py.globals.set("_qs_name", String(name));
    py.globals.set("_qs_args", JSON.stringify(args || {}));
    const out = py.runPython("webapi.call(_qs_name, _qs_args)");
    const got = JSON.parse(out);
    keep();
    if (!got.ok) {
      const e = new Error(got.error || "failed");
      e.trace = got.trace;
      throw e;
    }
    return got;
  }

  async function readFile(path) {
    const py = await ready();
    return py.FS.readFile(path);
  }

  // packages a tool needs only now and then (numpy and OpenCV for the
  // revision tracker): loaded the first time that tool runs
  async function ensure(pkgs, progress) {
    const py = await ready(progress);
    let feats = {};
    try { feats = await (await fetch(new URL("version.json", BASE).href, { cache: "no-store" })).json(); } catch (e) { /* none */ }
    const want = (pkgs || []).filter((p) => (feats.later || []).includes(p));
    const wheels = feats.wheels || {};
    const big = want.filter((p) => !wheels[p]);
    if (big.length) {
      if (progress) progress("Loading the picture tools (first time only, about 13 MB)…");
      await py.loadPackage(big);
    }
    // small pure-Python helpers (segno for QR codes) come as wheel files
    const small = want.filter((p) => wheels[p]);
    if (small.length) {
      const mp = py.pyimport("micropip");
      for (const p of small) {
        const w = wheels[p];
        const b = new Uint8Array(await (await fetch(new URL("pyodide/" + w, BASE).href)).arrayBuffer());
        py.FS.writeFile("/tmp/" + w, b);
        await mp.install.callKwargs("emfs:/tmp/" + w, { deps: false });
      }
    }
    return want;
  }

  window.QSPy = { ready, call, readFile, ensure, loaded: () => !!loading,
                  // "idle", "loading" or "ready" (the warm-up's tests)
                  state: () => (!loading ? "idle" : done ? "ready" : "loading") };
})();
