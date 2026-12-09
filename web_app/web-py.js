// QuantiSheet on the web - the desktop's own Python in the browser (web
// stage W3). Pyodide (Python 3.13 built for WebAssembly) and PyMuPDF are
// loaded from this site the first time Estimate is opened - about 25 MB,
// then kept by the browser - and the desktop's estimating code
// (app/webapi.py) runs on the job PDF, here, on this device. Nothing is
// sent anywhere: the files come from this same site, the job never
// leaves the page.
(function () {
  "use strict";
  let loading = null;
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

  function ready(progress) {
    if (!loading) {
      loading = load(progress).catch((e) => { loading = null; throw e; });
    }
    return loading;
  }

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
      if (progress) progress("Loading the sheet comparer (first time only, about 13 MB)…");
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

  window.QSPy = { ready, call, readFile, ensure, loaded: () => !!loading };
})();
