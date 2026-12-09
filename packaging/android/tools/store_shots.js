// Store pictures for Google Play and the Amazon Appstore: the start
// screen, a plan open, Takeoff with a measured length, and Edit, at a
// phone, a 7-inch tablet and a 10-inch tablet size.
//
// They are drawn by Chromium (the engine of the Android web view) from the
// bundled web build with the app's own bridge, at Android screen sizes;
// they are not captures of an Android device. The plan is made up
// (tools/make_sample_pdf.py).
//
//   node packaging/android/tools/store_shots.js OUT_DIR [amazon]
"use strict";
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { serve, SAMPLE } = require("./web_check.js");

// Play: each side 320 to 3840 px, the long side at most twice the short.
const SIZES = [
  { dir: "phone", w: 412, h: 732, dpr: 3 },            // 1236 x 2196 (9:16)
  { dir: "tablet7", w: 600, h: 960, dpr: 2 },          // 1200 x 1920
  { dir: "tablet10", w: 1280, h: 800, dpr: 2 },        // 2560 x 1600, on its side
];

// Amazon Appstore: only 800x480, 1024x600, 1280x720, 1280x800, 1920x1080,
// 1920x1200 and 2560x1600, either way up. Chosen with "amazon" as the
// second argument.
const AMAZON = [
  { dir: "phone", w: 360, h: 640, dpr: 3 },            // 1080 x 1920
  { dir: "tablet7", w: 600, h: 960, dpr: 2 },          // 1200 x 1920
  { dir: "tablet10", w: 1280, h: 800, dpr: 2 },        // 2560 x 1600
];

async function main() {
  const out = process.argv[2];
  if (process.argv[3] === "amazon") SIZES.splice(0, SIZES.length, ...AMAZON);
  if (!out) throw new Error("usage: store_shots.js OUT_DIR");
  const server = await serve();
  const base = "http://127.0.0.1:" + server.address().port;
  const browser = await chromium.launch();
  const sample = fs.readFileSync(SAMPLE).toString("base64");
  for (const sz of SIZES) {
    const dir = path.join(out, sz.dir);
    fs.mkdirSync(dir, { recursive: true });
    const ctx = await browser.newContext({ viewport: { width: sz.w, height: sz.h },
      deviceScaleFactor: sz.dpr, hasTouch: true, isMobile: true });
    await ctx.addInitScript(() => { window.QSAndroid = { postMessage: () => {} }; });
    const page = await ctx.newPage();
    const vis = (sel) => page.locator(sel).filter({ visible: true }).first();
    const tap = async (sel) => {
      const l = vis(sel);
      if (!(await l.count())) return false;
      await l.tap(); await page.waitForTimeout(700); return true;
    };
    const shot = (n) => page.screenshot({ path: path.join(dir, n + ".png") });
    await page.goto(base + "/pdfjs/web/viewer.html");
    await page.waitForSelector("#qsWelcomeTitle", { state: "visible", timeout: 30000 });
    await page.waitForTimeout(1500);
    await shot("1-start");

    await page.evaluate(async (b64) => {
      window.QSNativeBridge.openBegin("Sample Plan A101.pdf");
      window.QSNativeBridge.openChunk(b64);
      await window.QSNativeBridge.openEnd();
    }, sample);
    await page.waitForTimeout(2500);
    const phone = sz.w < 700;
    // 2: the plan with the main tools (Edit starts on in the web build)
    if (phone) await tap("#qsEditBar button:has-text('Done')");
    else await tap("#qsWebEdit");
    await shot("2-plan-open");

    // 3: Takeoff with the sheet's own scale and one measured length
    if (!(await tap("#qsTakeoffBtn"))) await tap("#qsBottomBar button:has-text('Takeoff')");
    await tap("#qsTakeoffPanel button:has-text('Use it')");
    await tap("#qsTakeoffPanel button[data-tool=length]") ||
      await tap("#qsTakeoffPanel button:has-text('Length')");
    const box = await page.locator(".page canvas").first().boundingBox();
    if (box) {
      const at = (x, y) => [box.x + box.width * x / 1224, box.y + box.height * y / 792];
      for (const [x, y] of [at(160, 612), at(880, 612)]) {
        await page.touchscreen.tap(x, y);
        await page.waitForTimeout(500);
      }
      await tap("#qsTakeoffPanel button:has-text('Done')");
    }
    await page.waitForTimeout(800);
    await shot("3-takeoff");

    // 4: Edit
    if (!(await tap("#qsTakeoffBtn"))) await tap("#qsBottomBar button:has-text('Takeoff')");
    if (!(await tap("#qsWebEdit"))) await tap("#qsBottomBar button:has-text('Edit')");
    await page.waitForTimeout(800);
    await shot("4-edit");
    await ctx.close();
    console.log(sz.dir + " done");
  }
  await browser.close();
  server.close();
}

main().catch((e) => { console.error(e); process.exit(1); });
