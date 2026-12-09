// Unit checks of the web editor's PDF writing (web_app/web-edit.js), in
// Node, on made-up PDFs: node tools/web_test/edit_unit.js
const path = require('path');
const E = require(path.join(__dirname, '..', '..', 'web_app', 'web-edit.js'));
const { PDFLib } = E;
let bad = 0;
const say = (ok, what) => { console.log((ok ? 'ok   ' : 'FAIL ') + what); if (!ok) bad++; };

(async () => {
  // a made-up page: two lines in Helvetica
  const doc = await PDFLib.PDFDocument.create();
  const page = doc.addPage([612, 792]);
  const f = await doc.embedFont(PDFLib.StandardFonts.Helvetica);
  page.drawText('WALL TYPE A 16 FT', { x: 72, y: 700, size: 12, font: f });
  page.drawText('KEEP THIS LINE', { x: 72, y: 650, size: 12, font: f });
  const bytes = await doc.save({ useObjectStreams: false });
  const d2 = await PDFLib.PDFDocument.load(bytes);
  const p2 = d2.getPage(0);
  const content = E.pageContent(d2, p2);
  const runs = E.textRuns(content, null);
  say(runs.length === 2 && Math.abs(runs[0].x0 - 72) < 0.01 && Math.abs(runs[0].y0 - 700) < 0.01,
      'text runs found with their place: ' + runs.map((r) => r.x0.toFixed(1) + ',' + r.y0.toFixed(1)).join(' '));
  // change the first line
  const w = f.widthOfTextAtSize('WALL TYPE A 16 FT', 12);
  const rect = [72, 700 - 3, 72 + w, 700 + 11];
  const got = await E.writeEdits(d2, { texts: [{ page: 0, orig: { rect, str: 'WALL TYPE A 16 FT' }, x: 72, y: 700,
                                                 str: 'WALL TYPE B 18 FT', size: 12, font: 'Helvetica', color: '#000000' }],
                                       shapes: [{ page: 0, kind: 'rect', x1: 60, y1: 600, x2: 300, y2: 640, color: '#d32f2f', width: 2 },
                                                { page: 0, kind: 'whiteout', x1: 400, y1: 400, x2: 500, y2: 450 },
                                                { page: 0, kind: 'arrow', x1: 100, y1: 100, x2: 200, y2: 150, color: '#0000ff', width: 1 }] });
  say(got.report.removed === 1 && got.report.covered === 0, 'the old words came out of the page (not covered): ' + JSON.stringify(got.report));
  const out = await d2.save();
  const d3 = await PDFLib.PDFDocument.load(out);
  const text = Buffer.from(E.pageContent(d3, d3.getPage(0))).toString('latin1');
  if (process.env.SHOW) console.log(JSON.stringify(text));
  // pdf-lib writes text as hex: look for the strings both ways
  const hex = (s) => Buffer.from(s, 'latin1').toString('hex').toUpperCase();
  const has = (s) => text.includes('(' + s + ')') || text.toUpperCase().includes('<' + hex(s) + '>');
  say(!has('WALL TYPE A 16 FT'), 'the old words are not in the page any more');
  say(has('WALL TYPE B 18 FT') && has('KEEP THIS LINE'), 'the new words and the untouched line are');
  say((text.match(/ l\n/g) || []).length >= 4 && /\nS\n/.test(text), 'shapes drawn (path and stroke commands)');
  // pages: reverse, rotate the first, add a blank
  const two = await PDFLib.PDFDocument.create();
  two.addPage([612, 792]); two.addPage([792, 612]);
  const tb = await two.save();
  const pg = await E.applyPages(tb, [{ from: 1, rotate: 90 }, { blank: true, size: [612, 792] }, { from: 0, rotate: 0 }]);
  const d4 = await PDFLib.PDFDocument.load(pg);
  say(d4.getPageCount() === 3 && d4.getPage(0).getWidth() === 792 && d4.getPage(0).getRotation().angle === 90,
      'pages reordered, rotated and a blank added: ' + d4.getPages().map((p) => p.getWidth() + 'x' + p.getHeight() + '@' + p.getRotation().angle).join(' '));
  // a TJ run with kerning, and an unknown font: drawn invisibly, line kept
  const raw = new TextEncoder().encode('BT /F9 10 Tf 1 0 0 1 50 500 Tm [(AB) -200 (CD)] TJ (EF) Tj ET');
  const r2 = E.removeRuns(raw, [[49, 498, 80, 510]], null);
  const s2 = new TextDecoder().decode(r2.bytes);
  say(/3 Tr \[\(AB\) -200 \(CD\)\] TJ 0 Tr/.test(s2) && /\(EF\) Tj/.test(s2) && r2.cleared[0] === false,
      'a run in a font with unknown widths is hidden but reported not cleared: ' + s2);
  const r3 = E.removeRuns(raw, [[49, 498, 71, 510]], () => ({ width: 1, count: 2 }));
  const s3 = new TextDecoder().decode(r3.bytes);
  say(/\[-?\d+(\.\d+)?\] TJ \(EF\) Tj/.test(s3) && r3.cleared[0], 'with known widths it becomes an empty move of the same length: ' + s3);
  // Fill & Sign's ink: one round-ended path in the signature's blue, in its box
  const d5 = await PDFLib.PDFDocument.create();
  d5.addPage([612, 792]);
  const ink = { page: 0, kind: 'ink', x1: 100, y1: 200, x2: 250, y2: 250, color: '#0d1f78', width: 1.8,
                strokes: [[[0, 0], [0.5, 1], [1, 0.5]], [[0.2, 0.2]]] };
  await E.writeEdits(d5, { texts: [], shapes: [ink] });
  const t5 = Buffer.from(E.pageContent(d5, d5.getPage(0))).toString('latin1');
  say(/1 J/.test(t5) && /1 j/.test(t5) && /0\.05\d* 0\.12\d* 0\.47\d* RG/.test(t5) &&
      /100 200 m\s+175 250 l\s+250 225 l\s+S/.test(t5) && /130 210 m\s+130\.01 210 l\s+S/.test(t5),
      'a signature is saved as round-ended strokes in its box (a dot too)');
  say(E.inkPoints(Object.assign({}, ink, { x1: 0, x2: 300 }))[0][1][0] === 150, 'moving or resizing the box carries the strokes');
  console.log(bad ? bad + ' failed' : 'all ok');
  process.exit(bad ? 1 : 0);
})().catch((e) => { console.log('FAIL', e.stack); process.exit(1); });
