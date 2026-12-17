// The live-collaboration phone page in a room that
// tools/collab_estlink_shots.py OUT_DIR --hold keeps open: the Team panel
// (who's measuring what) and a markup locked by an estimator on a PC.
//   node tools/web_test/collab_phone.js OUT_DIR [PDFJS_BUILD_DIR]
// PDFJS_BUILD_DIR: pdfjs-dist 3.11.174's build folder, served in place of
// cdnjs when this machine can't reach it.
const fs = require("fs"), path = require("path");
const { chromium, devices } = require("playwright");
(async () => {
  const out = process.argv[2], pdfjs = process.argv[3];
  const live = JSON.parse(fs.readFileSync(path.join(out, "live.json"), "utf8"));
  const browser = await chromium.launch();
  for (const [name, dev] of [["iphone", devices["iPhone 13"]], ["ipad", devices["iPad (gen 7)"]]]) {
    const ctx = await browser.newContext({ ...dev, serviceWorkers: "block" });
    await ctx.addInitScript(() => localStorage.setItem("quantisheet.name", "Sam (field)"));
    const page = await ctx.newPage();
    if (pdfjs) {
      await page.route(/cdnjs\.cloudflare\.com\/.*pdf(\.worker)?\.min\.js$/, (r) =>
        r.fulfill({ path: path.join(pdfjs, r.request().url().includes("worker") ? "pdf.worker.min.js" : "pdf.min.js"),
                    contentType: "application/javascript" }));
    }
    await page.goto(`http://127.0.0.1:${live.http}/#r=${live.room}&k=${live.key}&w=${live.ws}`);
    await page.waitForSelector("#stack:not([hidden])", { timeout: 20000 });
    await page.click("#next");
    await page.waitForTimeout(1500);
    await page.click("#teamBtn");
    await page.fill("#trade", "Electrical");
    await page.click("#claimBtn");
    await page.waitForTimeout(1200);
    await page.screenshot({ path: path.join(out, `5-${name}-team-and-lock.png`) });
    console.log("saved", name);
    await ctx.close();
  }
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
