// Checks the Android app's page side in Chromium (the engine the Android
// web view is built on), without an Android device: the bundled web build
// is served the way WebAssets.java serves it (bridge script first in the
// viewer page), and a stand-in for the app's QSAndroid object records the
// messages. For each screen size it:
//   1. waits for the bridge's "ready"
//   2. opens the sample plan through QSNativeBridge, as the app does
//   3. checks every button on screen is at least 44 px and inside the screen
//   4. taps Takeoff, then Save PDF, and checks a PDF comes back as an export
// and saves pictures to OUT_DIR.
//
//   python3 packaging/android/tools/prepare_assets.py
//   node packaging/android/tools/web_check.js [OUT_DIR] [--shots]
//
// It does not test the Java side; the emulator job in android-build.yml
// does that.
"use strict";
const fs = require("fs");
const http = require("http");
const path = require("path");
const { chromium } = require("playwright");

const ANDROID = path.dirname(__dirname);
const ASSETS = path.join(ANDROID, "app", "src", "main", "assets");
// QS_WEB_DIR=/path/to/an/unpacked/web/build tries another web build than
// the pinned one in the assets (before a re-pin)
const WEB = process.env.QS_WEB_DIR || path.join(ASSETS, "web");
const SAMPLE = path.join(ANDROID, "app", "src", "debug", "assets", "Sample Plan A101.pdf");
const args = process.argv.slice(2);
const OUT = args.find((a) => !a.startsWith("--")) || path.join(ANDROID, "build", "web-check");
const ONLY = (args.find((a) => a.startsWith("--only=")) || "").slice(7);

const MIME = { html: "text/html", js: "text/javascript", mjs: "text/javascript", css: "text/css",
  json: "application/json", ftl: "application/json", wasm: "application/wasm", svg: "image/svg+xml",
  png: "image/png", gif: "image/gif", pdf: "application/pdf", zip: "application/zip",
  whl: "application/zip", ttf: "font/ttf", md: "text/plain", txt: "text/plain" };

function bridgeScript() {
  return ["android-shim.js", "native-bridge.js", "android-after.js"]
    .map((n) => fs.readFileSync(path.join(ASSETS, "native", n), "utf8")).join("\n");
}

function serve() {
  const server = http.createServer((req, res) => {
    let p = decodeURIComponent(new URL(req.url, "http://x").pathname);
    if (p === "/_qsnative/bridge.js") {
      res.writeHead(200, { "Content-Type": "text/javascript" });
      return res.end(bridgeScript());
    }
    if (p.endsWith("/")) p += "index.html";
    const file = path.join(WEB, p);
    if (!file.startsWith(WEB) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.writeHead(404); return res.end("Not found");
    }
    const ext = path.extname(file).slice(1).toLowerCase();
    let body = fs.readFileSync(file);
    if (ext === "html") {
      body = Buffer.from(body.toString("utf8").replace(/<head[^>]*>/i,
        (m) => m + '\n<script src="/_qsnative/bridge.js"></script>'));
    }
    res.writeHead(200, { "Content-Type": MIME[ext] || "application/octet-stream",
      "Cache-Control": "no-cache" });
    res.end(body);
  });
  return new Promise((r) => server.listen(0, "127.0.0.1", () => r(server)));
}

// CSS px sizes of real Android screens (the web view's area is a little
// less: the status and navigation bars are taken off by the app)
const SCREENS = [
  { name: "phone", w: 412, h: 915, dpr: 2.625, touch: true },          // Pixel 8 class
  { name: "phone-small", w: 360, h: 640, dpr: 2, touch: true },        // small, older phones
  { name: "phone-sideways", w: 915, h: 412, dpr: 2.625, touch: true },
  { name: "tablet7", w: 600, h: 960, dpr: 2, touch: true },            // 7-inch tablet
  { name: "tablet10", w: 800, h: 1280, dpr: 2, touch: true },          // 10-inch tablet upright
  { name: "tablet10-sideways", w: 1280, h: 800, dpr: 2, touch: true }, // and on its side
];

async function run() {
  fs.mkdirSync(OUT, { recursive: true });
  const server = await serve();
  const base = "http://127.0.0.1:" + server.address().port;
  const browser = await chromium.launch();
  const sample = fs.readFileSync(SAMPLE).toString("base64");
  let failed = 0;
  const note = (ok, s) => { if (!ok) failed++; console.log((ok ? "  ok   " : "  FAIL ") + s); };

  for (const sc of SCREENS) {
    if (ONLY && sc.name !== ONLY) continue;
    console.log(sc.name + " " + sc.w + "x" + sc.h);
    const ctx = await browser.newContext({
      viewport: { width: sc.w, height: sc.h }, deviceScaleFactor: sc.dpr,
      hasTouch: sc.touch, isMobile: true,
      userAgent: "Mozilla/5.0 (Linux; Android 16; Pixel 8 Build/BP2A; wv) AppleWebKit/537.36 " +
        "(KHTML, like Gecko) Version/4.0 Chrome/141.0.0.0 Mobile Safari/537.36",
    });
    const msgs = [];
    const exportsDone = [];
    const parts = {};
    await ctx.exposeBinding("__qsPost", (_src, json) => {
      const m = JSON.parse(json);
      if (m.type === "exportBegin") parts[m.id] = { name: m.name, chunks: [] };
      else if (m.type === "exportChunk") parts[m.id].chunks.push(Buffer.from(m.data, "base64"));
      else if (m.type === "exportEnd") {
        exportsDone.push({ name: parts[m.id].name, data: Buffer.concat(parts[m.id].chunks) });
      } else msgs.push(m);
    });
    await ctx.addInitScript(() => {
      window.QSAndroid = { postMessage: (s) => window.__qsPost(s) };
    });
    const page = await ctx.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    await page.goto(base + "/pdfjs/web/viewer.html");
    const has = (t) => msgs.some((m) => m.type === t);
    const until = async (fn, ms) => {
      const t0 = Date.now();
      while (Date.now() - t0 < ms) { if (await fn()) return true; await page.waitForTimeout(200); }
      return false;
    };
    note(await until(() => has("ready"), 30000), "bridge says ready");
    const ready = msgs.find((m) => m.type === "ready") || {};
    note(ready.qsWeb === true && ready.hasOpen === true, "the QuantiSheet web build is the page");
    await page.waitForTimeout(1500);
    await page.screenshot({ path: path.join(OUT, sc.name + "-1-start.png") });
    const title = await page.evaluate(() => {
      const t = document.getElementById("qsWelcomeTitle");
      return t && t.firstChild ? t.firstChild.nodeValue.trim() : "";
    });
    note(title === "QuantiSheet", 'start screen says "QuantiSheet" (got "' + title + '")');

    // Open a PDF goes to the app's picker, not the browser's
    const openBtn = page.locator("#qsWebOpenBig");
    if (await openBtn.count()) {
      await openBtn.first().tap();
      note(await until(() => has("pickPDF"), 3000), "Open a PDF asks the app for its file picker");
    }

    // the app hands a PDF over
    await page.evaluate(async (b64) => {
      window.QSNativeBridge.openBegin("Sample Plan A101.pdf");
      const step = 4 * 20000;
      for (let i = 0; i < b64.length; i += step) window.QSNativeBridge.openChunk(b64.slice(i, i + step));
      window.QSNativeBridge.openEnd();
    }, sample);
    note(await until(() => has("opened"), 30000), "sample plan opened through the bridge");
    note(!has("foreignDoc"), "the plan counts as the file the app handed over");
    await page.waitForTimeout(2500);
    await page.screenshot({ path: path.join(OUT, sc.name + "-2-plan.png") });

    // every visible button: finger-sized and on screen
    const small = await page.evaluate(() => {
      const out = [];
      const vw = window.innerWidth, vh = window.innerHeight;
      for (const el of document.querySelectorAll("button, select, a[href], input:not([type=hidden])")) {
        const r = el.getBoundingClientRect();
        const st = getComputedStyle(el);
        if (!r.width || !r.height || st.visibility === "hidden" || st.display === "none") continue;
        if (r.bottom <= 0 || r.top >= vh || r.right <= 0 || r.left >= vw) continue;
        const top = document.elementFromPoint(Math.min(vw - 1, Math.max(0, r.left + r.width / 2)),
          Math.min(vh - 1, Math.max(0, r.top + r.height / 2)));
        if (!top || !(el === top || el.contains(top) || top.contains(el))) continue;
        const label = (el.id || el.textContent || el.title || el.tagName).trim().slice(0, 28);
        if (r.height < 43.5 || r.width < 43.5) out.push(label + " " + Math.round(r.width) + "x" + Math.round(r.height));
        else if (r.left < -1 || r.right > vw + 1 || r.bottom > vh + 1) {
          // a bar that scrolls (the tablet's tool rail on a short screen) may
          // have its last button part way out; anything else may not
          let p = el.parentElement, scrolls = false;
          for (; p && p !== document.body; p = p.parentElement) {
            const o = getComputedStyle(p);
            if (/(auto|scroll)/.test(o.overflowY + o.overflowX)) { scrolls = true; break; }
          }
          if (!scrolls) out.push(label + " runs off the screen");
        }
      }
      return out;
    });
    note(small.length === 0, "buttons with a plan open are 44 px or more and on screen" +
      (small.length ? ": " + small.join("; ") : ""));

    // Takeoff: on the top bar of a tablet; on a phone, leave Edit (Done)
    // and it is under More tools
    const vis = (sel) => page.locator(sel).filter({ visible: true }).first();
    let takeoff = vis("#qsTakeoffBtn");
    if (!(await takeoff.count())) {
      const done = vis("#qsEditBar button:has-text('Done')");
      if (await done.count()) { await done.tap(); await page.waitForTimeout(600); }
      takeoff = vis("#qsBottomBar button:has-text('Takeoff')");
      if (!(await takeoff.count())) {
        const more = vis("#qsMoreTools");
        if (await more.count()) { await more.tap(); await page.waitForTimeout(600); }
        await page.screenshot({ path: path.join(OUT, sc.name + "-2b-more-tools.png") });
        takeoff = vis("button:has-text('Takeoff')");
      }
    }
    if (await takeoff.count()) {
      await takeoff.tap();
      await page.waitForTimeout(1200);
      const cal = await page.locator("#qsTakeoffPanel button[data-tool=calibrate]").first().isVisible().catch(() => false);
      note(cal, "Takeoff shows Calibrate");
      const use = vis("#qsTakeoffPanel button:has-text('Use it')");
      if (await use.count()) { await use.tap(); await page.waitForTimeout(500); }
      await page.screenshot({ path: path.join(OUT, sc.name + "-3-takeoff.png") });
    } else {
      note(false, "Takeoff button found");
    }

    // Save PDF comes to the app as an export named after the open file
    const saved = await page.evaluate(() => {
      const b = document.querySelector("#qsWebSavePdf") ||
        [...document.querySelectorAll("button")].find((x) => /^Save PDF/.test(x.textContent.trim()));
      if (!b) return false;
      b.click();
      return true;
    });
    if (saved) {
      const ok = await until(() => exportsDone.length > 0, 60000);
      const e = exportsDone[0];
      note(ok && e.name === "Sample Plan A101.pdf" && e.data.subarray(0, 5).toString() === "%PDF-",
        "Save PDF hands the app a PDF named after the open file" +
        (e ? " (" + e.name + ", " + e.data.length + " bytes)" : ""));
    } else {
      note(false, "Save PDF button found");
    }
    note(errors.length === 0, "no page errors" + (errors.length ? ": " + errors.slice(0, 3).join(" | ") : ""));
    await ctx.close();
  }
  await browser.close();
  server.close();
  console.log(failed ? failed + " check(s) failed" : "all checks passed");
  process.exit(failed ? 1 : 0);
}

if (require.main === module) run().catch((e) => { console.error(e); process.exit(1); });
module.exports = { serve, SAMPLE };
