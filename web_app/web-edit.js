// QuantiSheet on the web - full PDF editing: change and delete the words already in the PDF, move text,
// white-out, shapes, page tools, and Save PDF keeping all of it).
//
// PDF.js shows the PDF and adds notes, drawing, highlights and pictures
// (its own editing tools). What it can't do - change the PDF's own text
// and pages - is done here with pdf-lib (MIT, pdf-lib.min.js beside this
// file), in the browser. Nothing leaves the device.
//
// The edit bar (under the toolbar while Edit is on):
//   Select   pick a shape or changed text: drag to move, Delete removes
//   Text     tap words of the PDF to change them (or empty paper to add
//            new text); drag them to move them; clear the box to delete.
//            On a phone (web-phone.js's layout) a tap picks the words
//            first: a box with a handle at each corner,
//            and Edit / Delete above it. Drag the box to move the words,
//            a corner to make them bigger or smaller, tap the box (or
//            Edit) to type. One finger still scrolls the page with Text on.
//   White-out  a white box that covers what's under it
//   Redact   a box in the picked colour (black unless changed); on Save PDF everything under it is removed for
//            good and checked (web-redact.js runs the desktop's redaction
//            and its proof); the rest of the page stays text
//   Find & Redact  Search & Redact: words, phone numbers, emails, SSNs,
//            card numbers, dates or a regular expression, each match
//            marked with a Redact box (web-redact.js)
//   Rectangle, Ellipse, Line, Arrow
//   Font, size, colour - for the text or shape picked
//   Pages    delete, rotate, reorder, insert (a blank page or pages from
//            another PDF)
//
// How a changed word is written: the PDF's own text drawing commands for
// those words are taken out of the page (the space they took is kept, so
// the rest of the line doesn't move) and the new words are drawn in their
// place in a standard font. When the words can't be found in the page's
// commands (text inside a form, an unusual font) they are covered with
// white instead, and the new words drawn on top.
(function () {
  "use strict";
  const PDFLib = (typeof self !== "undefined" && self.PDFLib) ||
    (typeof require !== "undefined" ? require("./pdf-lib.min.js") : null);

  // ---- content stream reading (also used by the tests in Node) -----------
  const WS = new Set([0, 9, 10, 12, 13, 32]);
  const DELIM = new Set("()<>[]{}/%".split("").map((c) => c.charCodeAt(0)));

  // tokens: {t: "num"|"name"|"str"|"hex"|"op"|"[" |"]"|"<<"|">>", v, s, e}
  // (s, e: byte offsets in the stream)
  function tokenize(b) {
    const out = [];
    let i = 0;
    const n = b.length;
    while (i < n) {
      const c = b[i];
      if (WS.has(c)) { i++; continue; }
      if (c === 37) {                                    // % comment
        while (i < n && b[i] !== 10 && b[i] !== 13) i++;
        continue;
      }
      const s = i;
      if (c === 40) {                                    // ( string )
        let depth = 1, j = i + 1;
        const bytes = [];
        while (j < n && depth) {
          const d = b[j];
          if (d === 92) {                                // backslash
            const e = b[j + 1];
            const map = { 110: 10, 114: 13, 116: 9, 98: 8, 102: 12,
                          40: 40, 41: 41, 92: 92 };
            if (e in map) { bytes.push(map[e]); j += 2; continue; }
            if (e >= 48 && e <= 55) {                    // octal
              let k = j + 1, v = 0, m = 0;
              while (m < 3 && b[k] >= 48 && b[k] <= 55) { v = v * 8 + b[k] - 48; k++; m++; }
              bytes.push(v & 255); j = k; continue;
            }
            if (e === 10 || e === 13) {                  // line continues
              j += 2; if (e === 13 && b[j] === 10) j++; continue;
            }
            bytes.push(e); j += 2; continue;
          }
          if (d === 40) depth++;
          if (d === 41) { depth--; if (!depth) { j++; break; } }
          bytes.push(d); j++;
        }
        out.push({ t: "str", v: bytes, s, e: j });
        i = j; continue;
      }
      if (c === 60 && b[i + 1] === 60) { out.push({ t: "<<", s, e: i + 2 }); i += 2; continue; }
      if (c === 62 && b[i + 1] === 62) { out.push({ t: ">>", s, e: i + 2 }); i += 2; continue; }
      if (c === 60) {                                    // <hex>
        let j = i + 1, hex = "";
        while (j < n && b[j] !== 62) {
          if (!WS.has(b[j])) hex += String.fromCharCode(b[j]);
          j++;
        }
        if (hex.length % 2) hex += "0";
        const bytes = [];
        for (let k = 0; k < hex.length; k += 2) bytes.push(parseInt(hex.substr(k, 2), 16) || 0);
        out.push({ t: "hex", v: bytes, s, e: j + 1 });
        i = j + 1; continue;
      }
      if (c === 91 || c === 93 || c === 123 || c === 125) {
        out.push({ t: String.fromCharCode(c), s, e: i + 1 }); i++; continue;
      }
      if (c === 47) {                                    // /Name
        let j = i + 1;
        while (j < n && !WS.has(b[j]) && !DELIM.has(b[j])) j++;
        out.push({ t: "name", v: String.fromCharCode(...b.subarray(i + 1, j)), s, e: j });
        i = j; continue;
      }
      let j = i;
      while (j < n && !WS.has(b[j]) && !DELIM.has(b[j])) j++;
      if (j === i) { i++; continue; }
      const word = String.fromCharCode(...b.subarray(i, j));
      if (/^[+-]?(\d+\.?\d*|\.\d+)$/.test(word)) {
        out.push({ t: "num", v: parseFloat(word), s, e: j });
      } else {
        out.push({ t: "op", v: word, s, e: j });
        if (word === "ID") {                             // inline image data
          let k = j + 1;
          while (k < n - 2 && !(WS.has(b[k - 1]) && b[k] === 69 && b[k + 1] === 73 &&
                 (k + 2 >= n || WS.has(b[k + 2])))) k++;
          j = k;                                          // EI is read next
        }
      }
      i = j;
    }
    return out;
  }

  function mul(m, n) {
    return [m[0] * n[0] + m[1] * n[2], m[0] * n[1] + m[1] * n[3],
            m[2] * n[0] + m[3] * n[2], m[2] * n[1] + m[3] * n[3],
            m[4] * n[0] + m[5] * n[2] + n[4], m[4] * n[1] + m[5] * n[3] + n[5]];
  }

  // Every text-showing command of a content stream with where it starts
  // and ends on the page (user space) and how far it advances the text
  // position: [{s, e, x0, y0, x1, y1, size, adv, font}] (s, e: byte
  // range of the command with its operands). widthOf(font, bytes) gives
  // the text-space advance of a string (or null when unknown).
  function textRuns(bytes, widthOf) {
    const toks = tokenize(bytes);
    const runs = [];
    let ctm = [1, 0, 0, 1, 0, 0];
    const stack = [];
    let tm = [1, 0, 0, 1, 0, 0], tlm = [1, 0, 0, 1, 0, 0];
    let font = null, size = 0, tl = 0, tc = 0, tw = 0, th = 1;
    let lost = false;                  // the text position is a guess
    let ops = [];                      // operands since the last operator
    let opStart = null;
    for (let k = 0; k < toks.length; k++) {
      const tk = toks[k];
      if (tk.t !== "op") {
        if (opStart === null) opStart = tk.s;
        ops.push(tk);
        continue;
      }
      const s = opStart === null ? tk.s : opStart;
      const num = (i) => (ops[i] && ops[i].t === "num" ? ops[i].v : 0);
      const v = tk.v;
      if (v === "q") stack.push(ctm);
      else if (v === "Q") { if (stack.length) ctm = stack.pop(); }
      else if (v === "cm" && ops.length >= 6) ctm = mul(ops.slice(-6).map((o) => o.v), ctm);
      else if (v === "BT") { tm = [1, 0, 0, 1, 0, 0]; tlm = tm.slice(); lost = false; }
      else if (v === "Tf") { font = ops[0] && ops[0].v; size = num(1); }
      else if (v === "TL") tl = num(0);
      else if (v === "Tc") tc = num(0);
      else if (v === "Tw") tw = num(0);
      else if (v === "Tz") th = num(0) / 100;
      else if (v === "Tm" && ops.length >= 6) { tm = ops.slice(-6).map((o) => o.v); tlm = tm.slice(); lost = false; }
      else if (v === "Td" || v === "TD") {
        lost = false;
        tlm = mul([1, 0, 0, 1, num(0), num(1)], tlm); tm = tlm.slice();
        if (v === "TD") tl = -num(1);
      } else if (v === "T*") { tlm = mul([1, 0, 0, 1, 0, -tl], tlm); tm = tlm.slice(); lost = false; }
      else if (v === "Tj" || v === "TJ" || v === "'" || v === "\"") {
        if (v === "'" || v === "\"") {
          if (v === "\"") { tw = num(0); tc = num(1); }
          tlm = mul([1, 0, 0, 1, 0, -tl], tlm); tm = tlm.slice();
          lost = false;
        }
        // the advance, in text space
        let adv = 0, known = true;
        const parts = v === "TJ" ? collectArray(toks, k) : ops.filter((o) => o.t === "str" || o.t === "hex");
        for (const p of parts) {
          if (p.t === "num") { adv -= p.v / 1000 * size * th; continue; }
          const w = widthOf ? widthOf(font, p.v) : null;
          if (w === null || w === undefined) { known = false; continue; }
          const spaces = p.v.filter((c) => c === 32).length;
          adv += (w.width * size + tc * w.count + tw * spaces) * th;
        }
        const trm = mul([size * th, 0, 0, size, 0, 0], tm);
        const m = mul(tm, ctm);
        const start = [m[4], m[5]];
        const endTm = mul([1, 0, 0, 1, adv, 0], tm);
        const me = mul(endTm, ctm);
        const full = mul(trm, ctm);
        const hgt = Math.hypot(full[2], full[3]);
        runs.push({ s, e: tk.e, x0: start[0], y0: start[1], x1: me[4], y1: me[5],
                    size: hgt, adv: known ? adv : null, fontSize: size, th, font, lost });
        tm = endTm;
        if (!known) lost = true;
      }
      ops = [];
      opStart = null;
    }
    return runs;
  }

  // the elements of the array just before toks[k] (a TJ's operand)
  function collectArray(toks, k) {
    let j = k - 1;
    if (!toks[j] || toks[j].t !== "]") return [];
    const items = [];
    j--;
    while (j >= 0 && toks[j].t !== "[") { items.unshift(toks[j]); j--; }
    return items.filter((t) => t.t === "num" || t.t === "str" || t.t === "hex");
  }

  // A run is inside a rectangle [x0, y0, x1, y1] (user space) when its
  // baseline sits in it and most of its length is over it.
  function runIn(run, r, tol) {
    tol = tol || 1;
    // a run going up or down the page (words on a sheet stored on its
    // side): the same test with the axes swapped
    if (run.x1 !== undefined && run.y1 !== undefined &&
        Math.abs(run.y1 - run.y0) > Math.abs(run.x1 - run.x0)) {
      return runIn({ x0: run.y0, x1: run.y1, y0: run.x0 }, [r[1], r[0], r[3], r[2]], tol);
    }
    const lo = Math.min(run.x0, run.x1 === undefined ? run.x0 : run.x1);
    const hi = Math.max(run.x0, run.x1 === undefined ? run.x0 : run.x1);
    const y = run.y0;
    if (y < r[1] - tol || y > r[3] + tol) return false;
    if (hi - lo < 0.5) return run.x0 >= r[0] - tol && run.x0 <= r[2] + tol;
    const over = Math.min(hi, r[2] + tol) - Math.max(lo, r[0] - tol);
    return over / (hi - lo) > 0.5;
  }

  // The stream with the runs in `rects` taken out. A run whose advance is
  // known is replaced by an empty move of the same length (the rest of the
  // line stays put); one whose advance isn't known is drawn invisibly
  // (text render mode 3) so the line doesn't move either - it can still
  // be copied, so that rectangle is reported as not cleared (it gets the
  // white cover too). Returns {bytes, cleared: [bool per rect]}.
  function removeRuns(bytes, rects, widthOf) {
    const runs = textRuns(bytes, widthOf);
    const cleared = rects.map(() => false);
    const dirty = rects.map(() => false);
    const cuts = [];
    for (const run of runs) {
      if (run.lost) continue;          // where it is can't be told
      const hit = rects.findIndex((r) => runIn(run, r));
      if (hit < 0) continue;
      let rep;
      if (run.adv !== null && run.fontSize) {
        const n = -run.adv * 1000 / (run.fontSize * (run.th || 1));
        rep = "[" + (Math.round(n * 1000) / 1000) + "] TJ";
        cleared[hit] = true;
      } else {
        const op = String.fromCharCode(...bytes.subarray(run.s, run.e));
        rep = "3 Tr " + op + " 0 Tr";
        dirty[hit] = true;
      }
      cuts.push([run.s, run.e, rep]);
    }
    if (!cuts.length) return { bytes, cleared };
    cuts.sort((a, b) => a[0] - b[0]);
    const pieces = [];
    let at = 0;
    for (const [s, e, rep] of cuts) {
      pieces.push(bytes.subarray(at, s));
      pieces.push(new TextEncoder().encode(rep));
      at = e;
    }
    pieces.push(bytes.subarray(at));
    const total = pieces.reduce((t, p) => t + p.length, 0);
    const out = new Uint8Array(total);
    let o = 0;
    for (const p of pieces) { out.set(p, o); o += p.length; }
    return { bytes: out, cleared: cleared.map((c, i) => c && !dirty[i]) };
  }

  // ---- pdf-lib: a page's fonts and content ---------------------------------
  // The 14 standard fonts often come without a widths table; their
  // widths are known (pdf-lib carries them). {name: [256 widths]}
  const STD = { "Helvetica": "Helvetica", "Helvetica-Bold": "HelveticaBold",
                "Helvetica-Oblique": "HelveticaOblique",
                "Helvetica-BoldOblique": "HelveticaBoldOblique",
                "Times-Roman": "TimesRoman", "Times-Bold": "TimesRomanBold",
                "Times-Italic": "TimesRomanItalic", "Times-BoldItalic": "TimesRomanBoldItalic",
                "Courier": "Courier", "Courier-Bold": "CourierBold",
                "Courier-Oblique": "CourierOblique", "Courier-BoldOblique": "CourierBoldOblique" };
  let stdCache = null;
  async function stdWidths() {
    if (stdCache) return stdCache;
    const scratch = await PDFLib.PDFDocument.create();
    const out = {};
    for (const [base, key] of Object.entries(STD)) {
      const f = await scratch.embedFont(PDFLib.StandardFonts[key]);
      const w = [];
      for (let c = 0; c < 256; c++) {
        try { w.push(f.widthOfTextAtSize(String.fromCharCode(c), 1000)); } catch (e) { w.push(undefined); }
      }
      out[base] = w;
    }
    stdCache = out;
    return out;
  }

  function stdFor(base, std) {
    if (!std || !base) return null;
    const b = base.replace(/^\/?[A-Z]{6}\+/, "").replace(/^\//, "");
    if (std[b]) return std[b];
    const bold = /bold/i.test(b), it = /italic|oblique/i.test(b);
    const fam = /times/i.test(b) ? "Times" : /courier/i.test(b) ? "Courier" :
      /arial|helvetica/i.test(b) ? "Helvetica" : null;
    if (!fam) return null;
    const name = fam === "Times" ? (bold && it ? "Times-BoldItalic" : bold ? "Times-Bold" :
      it ? "Times-Italic" : "Times-Roman") : fam + (bold && it ? "-BoldOblique" : bold ? "-Bold" :
      it ? "-Oblique" : "");
    return std[name] || null;
  }

  function widthReader(doc, page, std) {
    const N = PDFLib.PDFName;
    const cache = {};
    let fonts = null;
    try {
      const res = page.node.Resources();
      fonts = res && res.lookup(N.of("Font"));
    } catch (e) { fonts = null; }
    return function (name, bytes) {
      if (!fonts || !name) return null;
      if (!(name in cache)) cache[name] = readFont(doc, fonts, name, std);
      const f = cache[name];
      if (!f) return null;
      let width = 0, count = 0;
      if (f.two) {
        for (let i = 0; i + 1 < bytes.length; i += 2) {
          const cid = bytes[i] * 256 + bytes[i + 1];
          width += (cid in f.w ? f.w[cid] : f.dw) / 1000;
          count++;
        }
      } else {
        for (const c of bytes) {
          const w = f.w[c - f.first];
          if (w === undefined) return null;
          width += w / 1000;
          count++;
        }
      }
      return { width, count };
    };
  }

  function readFont(doc, fonts, name, std) {
    const N = PDFLib.PDFName;
    try {
      const f = fonts.lookup(N.of(name));
      if (!f) return null;
      const sub = f.lookup(N.of("Subtype"));
      if (sub && sub.toString() === "/Type0") {
        const enc = f.lookup(N.of("Encoding"));
        if (!enc || !/Identity-[HV]/.test(enc.toString())) return null;
        const d = f.lookup(N.of("DescendantFonts")).lookup(0);
        const dwv = d.lookup(N.of("DW"));
        const dw = dwv ? dwv.asNumber() : 1000;
        const w = {};
        const arr = d.lookup(N.of("W"));
        if (arr) {
          const a = arr.asArray().map((x) => doc.context.lookup(x) || x);
          for (let i = 0; i < a.length;) {
            const c = a[i].asNumber();
            const nxt = a[i + 1];
            if (nxt instanceof PDFLib.PDFArray) {
              nxt.asArray().forEach((v, k) => { w[c + k] = (doc.context.lookup(v) || v).asNumber(); });
              i += 2;
            } else {
              const c2 = nxt.asNumber(), val = a[i + 2].asNumber();
              for (let k = c; k <= c2; k++) w[k] = val;
              i += 3;
            }
          }
        }
        return { two: true, w, dw };
      }
      const widths = f.lookup(N.of("Widths"));
      const first = f.lookup(N.of("FirstChar"));
      if (!widths || !first) {
        const base = f.lookup(N.of("BaseFont"));
        const w = stdFor(base && base.toString(), std);
        return w ? { two: false, first: 0, w } : null;
      }
      return { two: false, first: first.asNumber(),
               w: widths.asArray().map((x) => (doc.context.lookup(x) || x).asNumber()) };
    } catch (e) {
      return null;
    }
  }

  function pageContent(doc, page) {
    const N = PDFLib.PDFName;
    const c = page.node.get(N.of("Contents"));
    if (!c) return new Uint8Array(0);
    const refs = c instanceof PDFLib.PDFArray ? c.asArray() : [c];
    const parts = [];
    for (const r of refs) {
      const st = doc.context.lookup(r);
      if (!st) continue;
      let data;
      if (st instanceof PDFLib.PDFRawStream) data = PDFLib.decodePDFRawStream(st).decode();
      else if (st.getUnencodedContents) data = st.getUnencodedContents();
      else continue;
      parts.push(data, new Uint8Array([10]));
    }
    const total = parts.reduce((t, p) => t + p.length, 0);
    const out = new Uint8Array(total);
    let o = 0;
    for (const p of parts) { out.set(p, o); o += p.length; }
    return out;
  }

  function setPageContent(doc, page, bytes) {
    const st = doc.context.flateStream(bytes);
    page.node.set(PDFLib.PDFName.of("Contents"), doc.context.register(st));
  }

  // ---- writing the edits into a PDF ----------------------------------------
  const FONTS = { "Helvetica": "Helvetica", "Helvetica Bold": "HelveticaBold",
                  "Times": "TimesRoman", "Times Bold": "TimesRomanBold",
                  "Courier": "Courier", "Script": "Script", "Script Bold": "ScriptBold" };

  // ---- the script font (Dec 22) --------------------------------------------
  // Dancing Script (SIL Open Font License 1.1), the same two files the
  // desktop ships (app/data/fonts), in the build's fonts/ folder with
  // fontkit (MIT), which pdf-lib needs to write a font of its own. Both
  // are loaded the first time the script font is used, not before.
  const SCRIPT_FILES = { Script: "DancingScript-Regular.ttf", ScriptBold: "DancingScript-Bold.ttf" };
  const SCRIPT_CSS = "'QS Script',cursive";
  function fontsBase() {
    try { return new URL("../../fonts/", document.baseURI || location.href).href; } catch (e) { return "fonts/"; }
  }
  function isScript(name) { return /^Script/.test(name || ""); }
  // the css family and weight a text's font is shown in on screen
  function cssFamily(name) {
    return isScript(name) ? SCRIPT_CSS : /Times/.test(name) ? "Times New Roman,serif" :
      /Courier/.test(name) ? "Courier New,monospace" : "Helvetica,Arial,sans-serif";
  }
  function cssWeight(name) { return /Bold/.test(name || "") ? "700" : "400"; }
  let scriptFaces = null;
  // the screen's copy of the font (an @font-face); redraw() once it's in
  function loadScriptFaces(redraw) {
    if (typeof document === "undefined" || !document.fonts) return Promise.resolve();
    if (!scriptFaces) {
      const base = fontsBase();
      const faces = [["400", SCRIPT_FILES.Script], ["700", SCRIPT_FILES.ScriptBold]].map(([w, f]) =>
        new FontFace("QS Script", "url(" + base + f + ")", { weight: w }));
      scriptFaces = Promise.all(faces.map((f) => f.load().then((ok) => { document.fonts.add(ok); }, () => null)));
    }
    return scriptFaces.then(() => { if (redraw) redraw(); });
  }
  // a script of the build's fonts/ folder (fontkit, or the font files as
  // script-fonts.js, which the build writes): a script tag, nothing else
  const scriptsLoading = {};
  function addFontScript(name, ready) {
    if (ready()) return Promise.resolve(ready());
    if (!scriptsLoading[name]) {
      scriptsLoading[name] = new Promise((res, rej) => {
        const s = document.createElement("script");
        s.src = fontsBase() + name;
        s.onload = () => (ready() ? res(ready()) : rej(new Error("couldn't load the script font")));
        s.onerror = () => { delete scriptsLoading[name]; rej(new Error("couldn't load the script font")); };
        document.head.appendChild(s);
      });
    }
    return scriptsLoading[name];
  }
  function loadFontkit() {
    if (typeof document === "undefined" && typeof require !== "undefined") {
      return Promise.resolve(require("./fonts/fontkit.umd.min.js"));
    }
    return addFontScript("fontkit.umd.min.js", () => self.fontkit);
  }
  // the font file's bytes (tests in Node read them from app/data/fonts)
  async function scriptBytes(key) {
    if (typeof document === "undefined" && typeof require !== "undefined") {
      const fs = require("fs"), path = require("path");
      return fs.readFileSync(path.join(__dirname, "..", "app", "data", "fonts", SCRIPT_FILES[key]));
    }
    const all = await addFontScript("script-fonts.js", () => self.QSScriptFonts);
    const bin = atob(all[SCRIPT_FILES[key]] || "");
    if (!bin) throw new Error("couldn't load the script font");
    const out = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
    return out;
  }

  function rgbOf(hex) {
    const m = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(hex || "#000000");
    const v = m ? m.slice(1).map((x) => parseInt(x, 16) / 255) : [0, 0, 0];
    return PDFLib.rgb(v[0], v[1], v[2]);
  }

  // what a standard font can't write is shown as "?"
  function writable(font, text) {
    let out = "";
    for (const ch of String(text)) {
      try { font.encodeText(ch); out += ch; } catch (e) { out += "?"; }
    }
    return out;
  }

  // edits: {texts: [{page, orig: {rect, str} | null, x, y, str, size, font,
  // color}], shapes: [{page, kind, x1, y1, x2, y2, color, width}]}
  // Returns {doc, redactPages: [index], report: {removed, covered}}.
  // the changed lines whose old words removeRuns can't take out of their
  // page (tried on a copy), taken out by the PDF engine: {bytes, done:
  // Set of those texts} or null (none, or no engine in this build - they
  // are then covered, and Save says so)
  async function stripUncleared(doc, edits) {
    const olds = (edits.texts || []).filter((t) => t.orig);
    if (!olds.length || !window.QSPy || !(window.QSRedact && await window.QSRedact.hasEngine())) return null;
    const trial = await PDFLib.PDFDocument.load(await doc.save({ useObjectStreams: false }), { updateMetadata: false });
    const pages = trial.getPages();
    const std = await stdWidths();
    const need = [];
    const byPage = {};
    for (const t of olds) (byPage[t.page] = byPage[t.page] || []).push(t);
    for (const [pi, list] of Object.entries(byPage)) {
      const page = pages[pi];
      if (!page) continue;
      let cleared = list.map(() => false);
      try {
        cleared = removeRuns(pageContent(trial, page), list.map((t) => t.orig.rect), widthReader(trial, page, std)).cleared;
      } catch (e) { /* not readable here: the engine tries */ }
      list.forEach((t, i) => { if (!cleared[i]) need.push(t); });
    }
    if (!need.length) return null;
    const IN = "/job/strip-in.pdf", OUT = "/job/strip-out.pdf";
    try {
      await window.QSPy.ready(() => null);
      const got = await window.QSPy.call("text_strip", { path: IN, out: OUT,
        boxes: need.map((t) => ({ page: t.page, rect: t.orig.rect })) },
        { [IN]: await doc.save({ useObjectStreams: false }) });
      const bytes = await window.QSPy.readFile(OUT);
      return { bytes, done: new Set(got.stripped.map((i) => need[i])) };
    } catch (e) {
      console.warn("edit: the engine couldn't take the old words out", e);
      return null;
    }
  }

  async function writeEdits(doc, edits, gone) {
    const pages = doc.getPages();
    const fonts = {};
    const font = async (name) => {
      const key = FONTS[name] || "Helvetica";
      if (!fonts[key]) {
        if (SCRIPT_FILES[key]) {
          doc.registerFontkit(await loadFontkit());
          fonts[key] = await doc.embedFont(await scriptBytes(key), { subset: false, features: { liga: false } });
        } else fonts[key] = await doc.embedFont(PDFLib.StandardFonts[key]);
      }
      return fonts[key];
    };
    const report = { removed: 0, covered: 0 };
    const std = await stdWidths();
    // 1) the old words out of each page's own content
    const byPage = {};
    for (const t of edits.texts || []) {
      if (gone && gone.has(t)) { report.removed++; continue; }   // the engine took them out
      if (t.orig) (byPage[t.page] = byPage[t.page] || []).push(t);
    }
    const redactPages = new Set();
    for (const s of edits.shapes || []) {
      if (s.kind === "redact") redactPages.add(s.page);
    }
    for (const [pi, list] of Object.entries(byPage)) {
      const page = pages[pi];
      if (!page) continue;
      const rects = list.map((t) => t.orig.rect);
      let cleared = rects.map(() => false);
      try {
        const got = removeRuns(pageContent(doc, page), rects, widthReader(doc, page, std));
        if (got.cleared.some(Boolean) || got.bytes) setPageContent(doc, page, got.bytes);
        cleared = got.cleared;
      } catch (e) {
        console.warn("edit: page text couldn't be read", e);
      }
      list.forEach((t, i) => {
        if (cleared[i]) { report.removed++; return; }
        report.covered++;
        const r = t.orig.rect;
        page.drawRectangle({ x: r[0] - 0.5, y: r[1] - 0.5, width: r[2] - r[0] + 1,
                             height: r[3] - r[1] + 1, color: PDFLib.rgb(1, 1, 1) });
      });
    }
    // 2) white-out under everything drawn new
    for (const s of edits.shapes || []) {
      if (s.kind !== "whiteout" && s.kind !== "redact") continue;
      const page = pages[s.page];
      if (!page) continue;
      const x = Math.min(s.x1, s.x2), y = Math.min(s.y1, s.y2);
      page.drawRectangle({ x, y, width: Math.abs(s.x2 - s.x1), height: Math.abs(s.y2 - s.y1),
                           color: s.kind === "redact" ? rgbOf(s.color || "#000000") : PDFLib.rgb(1, 1, 1) });
    }
    // 3) shapes
    for (const s of edits.shapes || []) {
      const page = pages[s.page];
      if (!page || s.kind === "whiteout" || s.kind === "redact") continue;
      const color = rgbOf(s.color), w = s.width || 1.5;
      // boxes, ovals, lines and arrows go in as markups the PDF keeps
      // apart from the page (a reader can select, move or delete them),
      // not drawn into it (chief's buyer test, Dec 16)
      if (MARKUP_KIND[s.kind] && addMarkup(doc, page, s, color, w)) continue;
      if (s.kind === "rect") {
        page.drawRectangle({ x: Math.min(s.x1, s.x2), y: Math.min(s.y1, s.y2),
                             width: Math.abs(s.x2 - s.x1), height: Math.abs(s.y2 - s.y1),
                             borderColor: color, borderWidth: w });
      } else if (s.kind === "ellipse") {
        page.drawEllipse({ x: (s.x1 + s.x2) / 2, y: (s.y1 + s.y2) / 2,
                           xScale: Math.abs(s.x2 - s.x1) / 2, yScale: Math.abs(s.y2 - s.y1) / 2,
                           borderColor: color, borderWidth: w });
      } else if (s.kind === "ink") {
        inkOps(page, s);
      } else if (POLY[s.kind]) {
        page.pushOperators(...polyOps(s, color, w));
      } else if (s.kind === "line" || s.kind === "arrow") {
        page.drawLine({ start: { x: s.x1, y: s.y1 }, end: { x: s.x2, y: s.y2 },
                        thickness: w, color });
        if (s.kind === "arrow") {
          for (const p of arrowHead(s, w)) {
            page.drawLine({ start: { x: s.x2, y: s.y2 }, end: p, thickness: w, color });
          }
        }
      }
    }
    // 4) the new words
    for (const t of edits.texts || []) {
      const page = pages[t.page];
      if (!page || !String(t.str || "").trim()) continue;
      const f = await font(t.font);
      page.drawText(writable(f, t.str), { x: t.x, y: t.y, size: t.size || 11,
                                          font: f, color: rgbOf(t.color),
                                          rotate: PDFLib.degrees(t.angle || 0) });
    }
    return { doc, redactPages: [...redactPages], report };
  }

  // Fill & Sign's ink (a signature, initials or a check mark): strokes kept
  // as 0..1 of its box in the PDF's own axes (u along x, v along y), so a
  // move or a resize only changes the box. One path, round ends, as the
  // desktop's Fill & Sign draws it.
  function inkPoints(s) {
    const w = s.x2 - s.x1, h = s.y2 - s.y1;
    return (s.strokes || []).map((st) => st.map(([u, v]) => [s.x1 + u * w, s.y1 + v * h]));
  }
  function inkOps(page, s) {
    const c = rgbOf(s.color || "#0d1f78");
    const ops = [PDFLib.pushGraphicsState(), PDFLib.setStrokingRgbColor(c.red, c.green, c.blue),
                 PDFLib.setLineWidth(s.width || 1.8), PDFLib.setLineCap(PDFLib.LineCapStyle.Round),
                 PDFLib.setLineJoin(PDFLib.LineJoinStyle.Round)];
    for (const st of inkPoints(s)) {
      if (!st.length) continue;
      ops.push(PDFLib.moveTo(st[0][0], st[0][1]));
      // a dot (one point) still shows: a round end on a tiny line
      if (st.length === 1) ops.push(PDFLib.lineTo(st[0][0] + 0.01, st[0][1]));
      for (const q of st.slice(1)) ops.push(PDFLib.lineTo(q[0], q[1]));
      ops.push(PDFLib.stroke());
    }
    ops.push(PDFLib.popGraphicsState());
    page.pushOperators(...ops);
  }

  // A shape as a PDF markup (annotation): a Square, Circle or Line with
  // its own look (an appearance stream), so every PDF reader shows it the
  // same and lists it as a markup. False if it couldn't be made; then it
  // is drawn into the page as before.
  const MARKUP_KIND = { rect: "Square", ellipse: "Circle", line: "Line", arrow: "Line",
                        cloud: "Square", callout: "FreeText", note: "Text",
                        polygon: "Polygon", polyline: "PolyLine" };
  // a polygon's or polyline's look: its corners joined (closed for a polygon)
  function polyOps(s, color, w) {
    const pts = s.pts || [];
    const ops = [PDFLib.pushGraphicsState(), PDFLib.setStrokingRgbColor(color.red, color.green, color.blue),
                 PDFLib.setLineWidth(w), PDFLib.setLineJoin(PDFLib.LineJoinStyle.Round),
                 PDFLib.setLineCap(PDFLib.LineCapStyle.Round)];
    pts.forEach((q, i) => ops.push(i ? PDFLib.lineTo(q[0], q[1]) : PDFLib.moveTo(q[0], q[1])));
    if (s.kind === "polygon") ops.push(PDFLib.closePath());
    ops.push(PDFLib.stroke(), PDFLib.popGraphicsState());
    return ops;
  }
  function addMarkup(doc, page, s, color, w) {
    try {
      const N = PDFLib.PDFName, ctx = doc.context;
      const pad = w / 2 + (s.kind === "arrow" ? Math.max(6, w * 5) : s.kind === "cloud" ? CLOUD_BUMP : 1);
      const x0 = Math.min(s.x1, s.x2) - pad, y0 = Math.min(s.y1, s.y2) - pad;
      const x1 = Math.max(s.x1, s.x2) + pad, y1 = Math.max(s.y1, s.y2) + pad;
      let ops, box = null;
      if (s.kind === "cloud") {
        ops = cloudOps(cloudPath(x0 + pad, y0 + pad, x1 - pad, y1 - pad), color, w);
      } else if (s.kind === "note") {
        ops = noteOps(x0 + pad, y0 + pad, 20);
      } else if (s.kind === "callout") {
        box = callout(s);
        ops = calloutOps(s, box, color, w, doc);
      } else if (POLY[s.kind]) {
        ops = polyOps(s, color, w);
      } else if (s.kind === "rect") {
        ops = PDFLib.drawRectangle({ x: Math.min(s.x1, s.x2), y: Math.min(s.y1, s.y2),
          width: Math.abs(s.x2 - s.x1), height: Math.abs(s.y2 - s.y1), borderColor: color, borderWidth: w,
          rotate: PDFLib.degrees(0), xSkew: PDFLib.degrees(0), ySkew: PDFLib.degrees(0) });
      } else if (s.kind === "ellipse") {
        ops = PDFLib.drawEllipse({ x: (s.x1 + s.x2) / 2, y: (s.y1 + s.y2) / 2,
          xScale: Math.abs(s.x2 - s.x1) / 2, yScale: Math.abs(s.y2 - s.y1) / 2, borderColor: color, borderWidth: w });
      } else {
        ops = PDFLib.drawLine({ start: { x: s.x1, y: s.y1 }, end: { x: s.x2, y: s.y2 }, thickness: w, color });
        if (s.kind === "arrow") {
          for (const p of arrowHead(s, w)) {
            ops = ops.concat(PDFLib.drawLine({ start: { x: s.x2, y: s.y2 }, end: p, thickness: w, color }));
          }
        }
      }
      let bb = [x0, y0, x1, y1];
      if (box) {
        bb = [Math.min(x0, box.box[0]) - pad, Math.min(y0, box.box[1]) - pad,
              Math.max(x1, box.box[2]) + pad, Math.max(y1, box.box[3]) + pad];
      }
      if (s.kind === "note") bb = [x0 + pad, y0 + pad, x0 + pad + 20, y0 + pad + 20];
      const res = box ? { Font: { Helv: helv(doc) } } : {};
      const ap = ctx.register(ctx.formXObject(ops, { BBox: bb, Resources: res }));
      const rgb = [color.red, color.green, color.blue];
      const now = new Date(), z = (n) => String(n).padStart(2, "0");
      const fields = {
        Type: "Annot", Subtype: MARKUP_KIND[s.kind], Rect: bb, C: s.kind === "note" ? [1, 0.96, 0.6] : rgb, F: 4,
        BS: { Type: "Border", W: w, S: "S" }, T: PDFLib.PDFString.of("QuantiSheet"),
        // a Tool Chest tool's subject (the desktop's Markups List groups by it)
        ...(s.subj ? { Subj: PDFLib.PDFString.of(String(s.subj).slice(0, 120)) } : {}),
        M: PDFLib.PDFString.of("D:" + now.getFullYear() + z(now.getMonth() + 1) + z(now.getDate()) +
          z(now.getHours()) + z(now.getMinutes()) + z(now.getSeconds())),
        NM: PDFLib.PDFString.of("qs-" + now.getTime().toString(36) + "-" + Math.random().toString(36).slice(2, 7)),
        AP: { N: ap },
      };
      if (s.kind === "line" || s.kind === "arrow") {
        fields.L = [s.x1, s.y1, s.x2, s.y2];
        fields.LE = [N.of("None"), N.of(s.kind === "arrow" ? "OpenArrow" : "None")];
      }
      if (s.kind === "cloud") fields.BE = { S: "C", I: 1 };
      if (POLY[s.kind]) fields.Vertices = [].concat(...s.pts);
      if (s.kind === "note") { fields.Name = "Comment"; fields.Open = false; }
      if (box) {
        fields.IT = "FreeTextCallout";
        fields.CL = [s.x1, s.y1, box.knee[0], box.knee[1], box.knee[0], box.knee[1]];
        fields.LE = "OpenArrow";
        fields.RD = [box.box[0] - bb[0], box.box[1] - bb[1], bb[2] - box.box[2], bb[3] - box.box[3]];
        fields.DA = PDFLib.PDFString.of("0 g /Helv 10 Tf");
      }
      if (s.note) fields.Contents = PDFLib.PDFHexString.fromText(String(s.note));
      const ref = ctx.register(ctx.obj(fields));
      page.node.addAnnot(ref);
      return true;
    } catch (e) {
      console.warn("edit: drawn into the page instead of a markup", e);
      return false;
    }
  }

  // a revision cloud: bumps (half circles as two curves each) along a box,
  // as [[x,y] start, then [c1x,c1y,c2x,c2y,x,y] curves...] in PDF points
  const CLOUD_BUMP = 8;     // how far a cloud's bumps reach past its box
  function cloudPath(x0, y0, x1, y1) {
    const pts = [], d = 12, k = 0.5523;
    const sides = [[x0, y0, x1, y0], [x1, y0, x1, y1], [x1, y1, x0, y1], [x0, y1, x0, y0]];
    const out = [[x0, y0]];
    for (const [ax, ay, bx, by] of sides) {
      const len = Math.hypot(bx - ax, by - ay);
      const n = Math.max(1, Math.round(len / d));
      const ux = (bx - ax) / n, uy = (by - ay) / n;
      // the outward side of a box drawn counter-clockwise (PDF y is up)
      const ox = uy / 2, oy = -ux / 2;
      for (let i = 0; i < n; i++) {
        const sx = ax + ux * i, sy = ay + uy * i, ex = sx + ux, ey = sy + uy;
        const mx = sx + ux / 2 + ox, my = sy + uy / 2 + oy;
        out.push([sx + ox * k, sy + oy * k, mx - ux / 2 * k, my - uy / 2 * k, mx, my]);
        out.push([mx + ux / 2 * k, my + uy / 2 * k, ex + ox * k, ey + oy * k, ex, ey]);
      }
    }
    pts.push(...out);
    return pts;
  }
  function svgPath(path, page) {
    let d = "";
    for (const q of path) {
      if (q.length === 2) { const a = toView(page, q[0], q[1]); d += "M" + a[0] + " " + a[1]; continue; }
      const a = toView(page, q[0], q[1]), b = toView(page, q[2], q[3]), c = toView(page, q[4], q[5]);
      d += "C" + a.join(" ") + " " + b.join(" ") + " " + c.join(" ");
    }
    return d + "Z";
  }
  function cloudOps(path, color, w) {
    const ops = [PDFLib.pushGraphicsState(), PDFLib.setStrokingRgbColor(color.red, color.green, color.blue),
                 PDFLib.setLineWidth(w), PDFLib.setLineJoin(PDFLib.LineJoinStyle.Round)];
    for (const q of path) {
      ops.push(q.length === 2 ? PDFLib.moveTo(q[0], q[1]) : PDFLib.appendBezierCurve(...q));
    }
    ops.push(PDFLib.closePath(), PDFLib.stroke(), PDFLib.popGraphicsState());
    return ops;
  }
  // a sticky note's icon: a yellow square with three lines
  function noteOps(x, y, size) {
    const ops = [PDFLib.pushGraphicsState(), PDFLib.setFillingRgbColor(1, 0.96, 0.62),
                 PDFLib.setStrokingRgbColor(0.55, 0.43, 0), PDFLib.setLineWidth(1),
                 PDFLib.rectangle(x + 0.5, y + 0.5, size - 1, size - 1), PDFLib.fillAndStroke()];
    for (let k = 1; k <= 3; k++) {
      const yy = y + size - size * k / 4.2;
      ops.push(PDFLib.moveTo(x + size * 0.2, yy), PDFLib.lineTo(x + size * 0.8, yy), PDFLib.stroke());
    }
    ops.push(PDFLib.popGraphicsState());
    return ops;
  }
  // a callout: the arrow's tip at (x1,y1), the words in a box at (x2,y2)
  function callout(s) {
    const wBox = Math.min(260, Math.max(40, wordsWide(String(s.note || " ")) + 10)), hBox = 18;
    const right = s.x2 >= s.x1;
    const bx0 = right ? s.x2 : s.x2 - wBox, by0 = s.y2 - hBox / 2;
    return { box: [bx0, by0, bx0 + wBox, by0 + hBox], knee: [right ? bx0 : bx0 + wBox, s.y2] };
  }
  // about how wide words are in 10 pt Helvetica
  function wordsWide(t) {
    let w = 0;
    for (const c of t) {
      w += c === " " ? 2.78 : /[A-Z]/.test(c) ? (/[MW]/.test(c) ? 8.6 : c === "I" ? 2.8 : 6.9)
        : /[0-9]/.test(c) ? 5.56 : /[ijlft.,:;'|!]/.test(c) ? 2.9 : /[mw]/.test(c) ? 8.0 : 5.4;
    }
    return w;
  }
  let helvRef = null, helvDoc = null;
  function helv(doc) {
    if (helvDoc !== doc) {
      helvDoc = doc;
      helvRef = doc.context.register(doc.context.obj({ Type: "Font", Subtype: "Type1", BaseFont: "Helvetica",
                                                         Encoding: "WinAnsiEncoding" }));
    }
    return helvRef;
  }
  function calloutOps(s, c, color, w) {
    const [bx0, by0, bx1, by1] = c.box;
    const txt = String(s.note || "").replace(/[^\x20-\x7e]/g, "?");
    let shown = txt;
    while (shown.length > 1 && wordsWide(shown) + 8 > bx1 - bx0) shown = shown.slice(0, -1);
    const ops = [PDFLib.pushGraphicsState(), PDFLib.setStrokingRgbColor(color.red, color.green, color.blue),
                 PDFLib.setLineWidth(w),
                 PDFLib.moveTo(s.x1, s.y1), PDFLib.lineTo(c.knee[0], c.knee[1]), PDFLib.stroke()];
    for (const p of arrowHead({ x1: c.knee[0], y1: c.knee[1], x2: s.x1, y2: s.y1 }, w)) {
      ops.push(PDFLib.moveTo(s.x1, s.y1), PDFLib.lineTo(p.x, p.y), PDFLib.stroke());
    }
    ops.push(PDFLib.setFillingRgbColor(1, 1, 1), PDFLib.rectangle(bx0, by0, bx1 - bx0, by1 - by0),
             PDFLib.fillAndStroke(), PDFLib.setFillingRgbColor(0, 0, 0),
             PDFLib.beginText(), PDFLib.setFontAndSize("Helv", 10),
             PDFLib.moveText(bx0 + 4, by0 + 5), PDFLib.showText(PDFLib.PDFString.of(shown)),
             PDFLib.endText(), PDFLib.popGraphicsState());
    return ops;
  }

  function arrowHead(s, w) {
    const a = Math.atan2(s.y2 - s.y1, s.x2 - s.x1);
    const len = Math.max(6, w * 5);
    return [a + Math.PI * 0.85, a - Math.PI * 0.85].map((b) => (
      { x: s.x2 + len * Math.cos(b), y: s.y2 + len * Math.sin(b) }));
  }

  // Page changes on a PDF's bytes. plan: [{from: old index, rotate: deg}
  // | {blank: true, size: [w, h]} | {insert: index in extra}]
  async function applyPages(bytes, plan, extraBytes) {
    let src = await PDFLib.PDFDocument.load(bytes, { ignoreEncryption: true });
    if (src.isEncrypted) {
      src = await PDFLib.PDFDocument.load(await unlocked(bytes, "page changes"));
      if (src.isEncrypted) throw lockedError("page changes");
    }
    const out = await PDFLib.PDFDocument.create();
    const extra = extraBytes ? await PDFLib.PDFDocument.load(extraBytes, { ignoreEncryption: true }) : null;
    const fromSrc = plan.filter((p) => p.from !== undefined).map((p) => p.from);
    const copied = fromSrc.length ? await out.copyPages(src, fromSrc) : [];
    const xs = plan.filter((p) => p.insert !== undefined).map((p) => p.insert);
    const copiedX = extra && xs.length ? await out.copyPages(extra, xs) : [];
    let a = 0, b = 0;
    for (const p of plan) {
      let pg;
      if (p.from !== undefined) pg = out.addPage(copied[a++]);
      else if (p.insert !== undefined) pg = out.addPage(copiedX[b++]);
      else pg = out.addPage(p.size || [612, 792]);
      if (p.rotate) {
        pg.setRotation(PDFLib.degrees(((pg.getRotation().angle + p.rotate) % 360 + 360) % 360));
      }
    }
    return out.save({ useObjectStreams: false });
  }

  if (typeof module !== "undefined" && module.exports && typeof window === "undefined") {
    module.exports = { tokenize, textRuns, removeRuns, runIn, writeEdits, applyPages,
                       pageContent, setPageContent, widthReader, inkPoints, PDFLib };
    return;
  }

  // ======================================================================
  // the page side
  // ======================================================================
  const NS = "http://www.w3.org/2000/svg";
  const edits = { texts: [], shapes: [] };
  let tool = null, sel = null, nextId = 1, app = null, editor = null;
  // a Tool Chest markup tool in use (Dec 22): its width and subject go on
  // what is drawn with it; any other pick of a tool puts it down
  let chestTool = null;
  const textCache = new Map();         // page -> [{str, rect, size, x, y}]
  const QSEdit = { reloading: false };
  window.QSEdit = QSEdit;

  function view(page) { return app.pdfViewer.getPageView(page); }
  // a changed text that is still exactly the PDF's own words, in their
  // place and look, is no edit (opened and left alone)
  function real(t) {
    if (!t.orig) return !!String(t.str || "").trim();
    const b = t.base || {};
    return !(t.str === b.str && t.x === b.x && t.y === b.y && t.size === b.size &&
             t.font === b.font && t.color === b.color);
  }
  function realEdits() {
    return { texts: edits.texts.filter(real), shapes: edits.shapes.slice() };
  }
  function hasEdits() { const r = realEdits(); return r.texts.length + r.shapes.length > 0; }

  // the bar
  const TOOLS = [["select", "Select", "Pick a changed text or a shape: drag to move it, Delete removes it"],
                 ["text", "Text", "Tap words of the PDF to change them, or empty paper to add text; drag to move"],
                 ["whiteout", "White-out", "Drag a white box over what should not show"],
                 ["redact", "Redact", "Drag a box (in the colour picked here); on Save PDF what's under it is removed for good, the rest stays text"],
                 ["rect", "▭", "Rectangle"], ["ellipse", "◯", "Ellipse"],
                 ["line", "╱", "Line"], ["arrow", "↗", "Arrow"],
                 ["polygon", "⬠", "Polygon: tap each corner, then the first corner again (or double-tap) to close it"],
                 ["polyline", "⌇", "Polyline: tap each point; double-tap (or Enter) to end it"],
                 ["cloud", "Cloud", "Revision cloud: drag a box around what changed"],
                 ["callout", "Callout", "Drag from what it points at to where the words go, then type them"],
                 ["note", "Note", "Tap where the note goes, then type it (a sticky note other PDF readers show too)"]];
  // markups that ask for words when they are drawn
  const WORDED = { callout: 1, note: 1 };

  function makeBar() {
    const css = document.createElement("style");
    css.textContent =
      "#qsEditBar{position:fixed;left:0;right:0;top:32px;z-index:100002;display:none;" +
      "flex-wrap:wrap;gap:4px;align-items:center;padding:4px 6px;background:#f6f8f7;" +
      "border-bottom:1px solid #c9d3d1;font:13px system-ui,sans-serif;color:#1d2b29}" +
      "body.qsEditing #qsEditBar{display:flex}" +
      // while editing, the takeoff column starts below the edit bar (on a
      // tablet the bar covered its Estimate and Service buttons)
      "@media (min-width: 700px){body.qsEditing #qsTakeoffPanel{top:var(--qsBarH,32px)!important}}" +
      "body.qsEditing #viewerContainer,body.qsEditing #sidebarContainer{top:var(--qsBarH,72px)!important}" +
      // 7 px each side: at 1440 px every tool fits on one row, Review too
      // (chief's retest, Dec 17)
      "#qsEditBar button{height:28px;padding:0 7px;border:1px solid #9fb3b0;border-radius:4px;" +
      "background:#fff;color:#1d2b29;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsEditBar button.on{background:#0e6a60;color:#fff;border-color:#0e6a60}" +
      "#qsEditBar button:disabled{opacity:.45;cursor:default}" +
      "#qsEditBar select,#qsEditBar input{height:28px;font:13px system-ui,sans-serif}" +
      "#qsEditBar input[type=number]{width:52px}" +
      "#qsEditBar .qsSep{width:1px;height:22px;background:#c9d3d1;margin:0 2px}" +
      "#qsEditNote:empty{display:none}" +
      // a phone: smaller buttons, so the bar takes less of the screen
      "@media (max-width:699px){#qsEditBar{gap:3px;padding:3px 4px}#qsEditBar button{height:26px;" +
      "padding:0 6px;font-size:12px}#qsEditBar select,#qsEditBar input{height:26px;font-size:12px}" +
      "#qsEditBar input[type=number]{width:44px}#qsEditNote{flex-basis:100%}}" +
      "svg.qsEditLayer{position:absolute;left:0;top:0;width:100%;height:100%;z-index:60;overflow:visible}" +
      // the words picked on a phone: a box with four corner handles (a
      // finger-sized hit area each) and Edit / Delete above it
      "#qsWordSel{position:absolute;z-index:65;box-sizing:border-box;border:2px solid #0e6a60;" +
      "border-radius:2px;touch-action:none;-webkit-user-select:none;user-select:none;" +
      "-webkit-touch-callout:none;-webkit-tap-highlight-color:transparent;background:rgba(14,106,96,.06)}" +
      "#qsWordSel .grab{position:absolute;left:0;right:0;top:50%;min-height:44px;height:100%;" +
      "transform:translateY(-50%);touch-action:none}" +
      "#qsWordSel .hd{position:absolute;width:32px;height:32px;margin:-16px 0 0 -16px;touch-action:none;z-index:2}" +
      "#qsWordSel .hd::after{content:'';position:absolute;left:9px;top:9px;width:10px;height:10px;" +
      "border-radius:50%;background:#fff;border:2px solid #0e6a60;box-shadow:0 1px 2px rgba(0,0,0,.3)}" +
      "#qsWordMenu{position:absolute;z-index:66;display:flex;gap:0;background:#1d2b29;border-radius:8px;" +
      "box-shadow:0 2px 8px rgba(0,0,0,.3);overflow:hidden;white-space:nowrap}" +
      "#qsWordMenu button{height:44px;min-width:64px;padding:0 14px;border:0;background:none;color:#fff;" +
      "font:600 15px system-ui,sans-serif;cursor:pointer;-webkit-tap-highlight-color:transparent}" +
      "#qsWordMenu button+button{border-left:1px solid #4d5f5c}" +
      // Fill & Sign: what was placed takes a finger (drag, the handles)
      // while the rest of the page still scrolls and zooms
      // (plain boxes over the page, not SVG shapes: Safari on an iPad
      // honours touch-action only on boxes)
      ".qsFsHits{position:absolute;left:0;top:0;width:100%;height:100%;z-index:65;pointer-events:none}" +
      ".qsFsHits>div{position:absolute;pointer-events:auto;touch-action:none;cursor:move;" +
      "-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;-webkit-tap-highlight-color:transparent}" +
      ".qsFsHits>.qsFsHandle{cursor:nwse-resize;border-radius:50%}.qsFsHits>.qsFsDel{cursor:pointer;border-radius:50%}" +
      "#qsTextBox{position:absolute;z-index:70;border:1px solid #0e6a60;background:#fff;" +
      "padding:0 2px;margin:0;outline:none;min-width:40px;box-shadow:0 1px 4px rgba(0,0,0,.25)}" +
      "#qsPages{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsPages .box{background:#fff;border-radius:8px;width:min(960px,96vw);max-height:92vh;" +
      "display:flex;flex-direction:column;font:14px system-ui,sans-serif;color:#1d2b29}" +
      "#qsPages .grid{overflow:auto;display:flex;flex-wrap:wrap;gap:10px;padding:12px}" +
      "#qsPages .pg{width:132px;border:2px solid #d5dedc;border-radius:6px;padding:4px;text-align:center;background:#fafcfb}" +
      "#qsPages .pg.sel{border-color:#0e6a60}#qsPages .pg canvas{max-width:120px;max-height:150px;" +
      "background:#fff;box-shadow:0 0 2px #888}#qsPages .pg button{height:26px;min-width:26px;margin:1px;" +
      "border:1px solid #9fb3b0;border-radius:4px;background:#fff;cursor:pointer}" +
      "#qsPages .bar{display:flex;flex-wrap:wrap;gap:6px;padding:10px 12px;border-top:1px solid #d5dedc}" +
      "#qsPages .bar button{height:32px;padding:0 12px;border:1px solid #0e6a60;border-radius:4px;" +
      "background:#fff;color:#0e6a60;font:600 13px system-ui,sans-serif;cursor:pointer}" +
      "#qsPages .bar button.go{background:#0e6a60;color:#fff}" +
      // dragging a page (mouse or a finger held on it): no text selection or
      // iOS call-out on the page; where it will land is a thick bar on that
      // side of the page under the pointer
      "#qsPages .pg{-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;cursor:grab;position:relative}" +
      "#qsPages .pg.lift{opacity:.35}#qsPages.dragging,#qsPages.dragging .pg{cursor:grabbing}" +
      "#qsPages .pg.dropL::before,#qsPages .pg.dropR::after{content:'';position:absolute;top:-2px;bottom:-2px;" +
      "width:6px;border-radius:3px;background:#0e6a60}" +
      "#qsPages .pg.dropL::before{left:-9px}#qsPages .pg.dropR::after{right:-9px}" +
      "#qsPagesGhost{position:fixed;z-index:200001;pointer-events:none;opacity:.85;transform:translate(-50%,-50%);" +
      "box-shadow:0 4px 14px rgba(0,0,0,.35);background:#fff;border:2px solid #0e6a60;border-radius:4px;" +
      "padding:2px;font:600 12px system-ui,sans-serif;color:#0e6a60;text-align:center}" +
      "#qsPagesGhost canvas{max-width:90px;max-height:112px;display:block}" +
      "#qsPages .bar input.to{width:64px;height:32px;box-sizing:border-box;border:1px solid #9fb3af;border-radius:4px;" +
      "padding:0 6px;font:14px system-ui,sans-serif}" +
      "#qsPages .bar label{align-self:center;font:13px system-ui,sans-serif;color:#1d2b29}" +
      // the tick on each page (Extract takes the ticked pages): a finger-sized corner
      "#qsPages .pg label.tick{position:absolute;top:0;left:0;width:44px;height:44px;cursor:pointer;z-index:1}" +
      "#qsPages .pg label.tick input{position:absolute;top:5px;left:5px;width:22px;height:22px;margin:0;cursor:pointer}" +
      "#qsPages .pg.ticked{background:#e3f3f0}" +
      "@media (pointer: coarse){#qsPages .pg button{height:40px;min-width:40px}#qsPages .pg{width:150px}" +
      "#qsPages .bar button,#qsPages .bar input.to{height:44px;font-size:16px}}";
    document.head.appendChild(css);
    const bar = document.createElement("div");
    bar.id = "qsEditBar";
    for (const [id, label, tip] of TOOLS) {
      const b = document.createElement("button");
      b.type = "button";
      b.dataset.edit = id;
      b.textContent = label;
      b.title = tip;
      b.addEventListener("click", () => setTool(tool === id ? null : id));
      bar.appendChild(b);
    }
    // Search & Redact, beside Redact (web-redact.js)
    const findRedact = document.createElement("button");
    findRedact.type = "button"; findRedact.id = "qsEditFindRedact"; findRedact.textContent = "Find & Redact";
    findRedact.dataset.qsShort = "Find";        // under its icon on a phone or an iPad
    findRedact.title = "Search & Redact: find words, phone numbers, emails, SSNs, card numbers or dates " +
      "and mark every match for redaction";
    findRedact.addEventListener("click", () => { setTool(null); if (window.QSRedact) window.QSRedact.open(); });
    bar.insertBefore(findRedact, bar.querySelector("[data-edit=rect]"));
    bar.appendChild(sep());
    const fontSel = document.createElement("select");
    fontSel.id = "qsEditFont";
    fontSel.title = "Font";
    for (const f of Object.keys(FONTS)) fontSel.add(new Option(f, f));
    const size = document.createElement("input");
    size.type = "number"; size.id = "qsEditSize"; size.min = "4"; size.max = "200";
    size.step = "0.5"; size.value = "11"; size.title = "Size";
    const color = document.createElement("input");
    color.type = "color"; color.id = "qsEditColor"; color.value = "#000000"; color.title = "Colour";
    for (const el of [fontSel, size, color]) {
      el.addEventListener("change", applyStyle);
      bar.appendChild(el);
    }
    // the script font is fetched the first time it's picked (Dec 22)
    fontSel.addEventListener("change", () => { if (isScript(fontSel.value)) loadScriptFaces(); });
    const del = document.createElement("button");
    del.type = "button"; del.id = "qsEditDelete"; del.textContent = "Delete";
    del.title = "Delete the text or shape picked";
    del.addEventListener("click", deleteSel);
    bar.appendChild(del);
    for (const [id, label, tip, fn] of [
      ["qsEditUndo", "Undo", "Undo the last edit or page change (Ctrl+Z)", () => QSEdit.undo()],
      ["qsEditRedo", "Redo", "Redo what was undone (Ctrl+Y)", () => QSEdit.redo()]]) {
      const b = document.createElement("button");
      b.type = "button"; b.id = id; b.textContent = label; b.title = tip; b.disabled = true;
      b.addEventListener("click", fn);
      bar.appendChild(b);
    }
    bar.appendChild(sep());
    const jobBtn = document.createElement("button");
    jobBtn.type = "button"; jobBtn.id = "qsEditJob"; jobBtn.textContent = "Save Job";
    jobBtn.title = "Download the job: the PDF with your edits and takeoff inside";
    jobBtn.addEventListener("click", () => window.QSJobs && window.QSJobs.saveJob());
    bar.appendChild(jobBtn);
    const pagesBtn = document.createElement("button");
    pagesBtn.type = "button"; pagesBtn.id = "qsEditPages"; pagesBtn.textContent = "Pages";
    pagesBtn.title = "Delete, rotate, reorder or insert pages";
    pagesBtn.addEventListener("click", () => openPages());
    bar.appendChild(pagesBtn);
    const note = document.createElement("span");
    note.id = "qsEditNote";
    note.style.cssText = "color:#4d5f5c;font-size:12px;margin-left:4px";
    bar.appendChild(note);
    document.body.appendChild(bar);
    // the bar sits right under the toolbar, however tall the toolbar is
    // (on a phone it takes two rows while editing)
    const tb = document.getElementById("toolbarContainer") ||
      document.querySelector(".toolbar");
    const parts = ["toolbarContainer", "toolbarViewer", "toolbarViewerRight"]
      .map((id) => document.getElementById(id)).filter(Boolean);
    const fit = () => {
      let top = 32;
      for (const el of parts) top = Math.max(top, Math.round(el.getBoundingClientRect().bottom));
      bar.style.top = top + "px";
      document.documentElement.style.setProperty("--qsBarH", (top + bar.offsetHeight) + "px");
    };
    const ro = new ResizeObserver(fit);
    ro.observe(bar);
    for (const el of parts) ro.observe(el);
    if (tb) ro.observe(tb);
    window.addEventListener("resize", fit);
    document.addEventListener("keydown", (e) => {
      if ((e.key === "Delete" || e.key === "Backspace") && sel && !editor &&
          !/INPUT|SELECT|TEXTAREA/.test((e.target && e.target.tagName) || "")) {
        e.preventDefault();
        deleteSel();
      }
      if (e.key === "Enter" && poly && !editor) { e.preventDefault(); finishPoly(); }
      if (e.key === "Escape" && !editor) setTool(isFs(tool) ? "fs" : null);
      // Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z (Command on a Mac or an iPad
      // keyboard), unless a box is being typed in or a takeoff is underway
      const k = (e.key || "").toLowerCase();
      if ((e.ctrlKey || e.metaKey) && !e.altKey && (k === "z" || k === "y") && !editor &&
          !/INPUT|SELECT|TEXTAREA/.test((e.target && e.target.tagName) || "") &&
          !(e.target && e.target.isContentEditable)) {
        const back = k === "z" && !e.shiftKey;
        if (back ? QSEdit.canUndo() : QSEdit.canRedo()) {
          e.preventDefault();
          e.stopPropagation();
          if (back) QSEdit.undo(); else QSEdit.redo();
        }
      }
    });
  }

  function sep() {
    const s = document.createElement("span");
    s.className = "qsSep";
    return s;
  }

  function say(text) {
    const n = document.getElementById("qsEditNote");
    if (n) n.textContent = text || "";
  }

  function setTool(t, keepSel, chest) {
    closeEditor(true);
    finishPoly();
    tool = t;
    chestTool = chest || null;
    if (!keepSel) sel = null;
    for (const b of document.querySelectorAll("#qsEditBar [data-edit]")) {
      b.classList.toggle("on", b.dataset.edit === tool);
    }
    if (tool) {
      // PDF.js's own tool and the takeoff tool step aside
      if (app.pdfViewer.annotationEditorMode > 0) {
        app.eventBus.dispatch("switchannotationeditormode", { source: window, mode: 0 });
      }
      if (window.QSTakeoff && typeof window.QSTakeoff.stop === "function") window.QSTakeoff.stop();
    }
    say({ text: phone() ? "Tap words to pick them: drag the box to move them, a corner to resize, " +
                          "tap the box to type. Tap empty paper to add text." :
            "Tap words to change them, or empty paper to add text. Drag words to move them.",
          redact: "Redact: on Save PDF what's under the box is removed for good and checked; the rest of the page stays text.",
          whiteout: "White-out covers; the words under it are still in the file. Use Redact to remove them.",
          select: "Pick a changed text or a shape to move or delete it." }[tool] || "");
    if (tool === "text") readAhead();
    drawAll();
    document.dispatchEvent(new CustomEvent("qsedittool", { detail: { tool } }));
  }

  // the phone layout (web-phone.js) is on
  function phone() { return document.body.classList.contains("qsPhone"); }

  // the words of the pages on screen, read ahead, so a tap needs no wait
  // (an iPhone only opens its keyboard for a box focused right in the tap)
  function readAhead() {
    if (!app || !app.pdfDocument) return;
    for (let i = 0; i < app.pdfViewer.pagesCount; i++) {
      const pv = view(i);
      if (pv && pv.div && pv.viewport && pv.renderingState) words(i).catch(() => null);
    }
  }

  // the font, size and colour boxes show the picked text's
  function showStyle(t) {
    document.getElementById("qsEditFont").value = t.font || "Helvetica";
    document.getElementById("qsEditSize").value = t.size || 11;
    document.getElementById("qsEditColor").value = t.color || "#000000";
  }

  // an editing tool of PDF.js picked: ours steps aside
  function otherToolPicked(e) {
    if (e && e.mode > 0 && tool) setTool(null);
  }

  // ---- the overlay -----------------------------------------------------
  function layer(page) {
    const pv = view(page);
    if (!pv || !pv.div || !pv.viewport) return null;
    let svg = pv.div.querySelector("svg.qsEditLayer");
    if (!svg) {
      svg = document.createElementNS(NS, "svg");
      svg.setAttribute("class", "qsEditLayer");
      svg.addEventListener("pointerdown", (e) => down(e, page, svg));
      svg.addEventListener("pointermove", (e) => move(e, page, svg));
      svg.addEventListener("pointerup", (e) => up(e, page, svg));
      // Fill & Sign: a tap places (the browser's own click: Safari on an
      // iPad may cancel the pointer of a tap where the page can scroll)
      svg.addEventListener("click", (e) => fsClick(e, page, svg));
      svg.addEventListener("pointercancel", () => {
        if (drag && drag.page === page && drag.mode !== "new") drag = null;
      });
      pv.div.appendChild(svg);
    }
    // Fill & Sign: the page scrolls and zooms under a finger; only a tap
    // (with a tool picked) and what was placed take it. On a phone, Text
    // leaves one finger free to scroll (the picked words' box takes the
    // drags); every other tool draws with the finger
    const fs = isFs(tool);
    svg.style.pointerEvents = tool && !(tool === "fs" && !(drag && drag.page === page)) ? "auto" : "none";
    svg.style.touchAction = fs ? "manipulation" : !tool ? "auto" :
      tool === "text" && phone() ? "manipulation" : "none";
    svg.style.cursor = tool === "text" ? "text" : tool ? "crosshair" : "";
    return svg;
  }

  function toPdf(page, svg, e) {
    const r = svg.getBoundingClientRect();
    return view(page).viewport.convertToPdfPoint(e.clientX - r.left, e.clientY - r.top);
  }

  function toView(page, x, y) { return view(page).viewport.convertToViewportPoint(x, y); }

  // how far the PDF's own page is turned to be read (its /Rotate): new
  // words are written at that angle so they read across the screen
  function pageTurn(page) {
    const pv = view(page);
    const r = pv && pv.pdfPage ? pv.pdfPage.rotate : 0;
    return ((r || 0) % 360 + 360) % 360;
  }

  // a step of `d` points down the page as it is read, in user space
  function belowBy(page, d) {
    const r = pageTurn(page) * Math.PI / 180;
    return [Math.sin(r) * d, -Math.cos(r) * d];
  }

  function el(name, attrs) {
    const n = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
    return n;
  }

  function rectView(page, r) {
    const a = toView(page, r[0], r[1]), b = toView(page, r[2], r[3]);
    return { x: Math.min(a[0], b[0]), y: Math.min(a[1], b[1]),
             w: Math.abs(b[0] - a[0]), h: Math.abs(b[1] - a[1]) };
  }

  function draw(page) {
    const svg = layer(page);
    if (!svg) return;
    while (svg.firstChild) svg.removeChild(svg.firstChild);
    const scale = view(page).viewport.scale;
    for (const s of edits.shapes) {
      if (s.page !== page) continue;
      const on = sel === s;
      const color = s.color || "#d32f2f", w = (s.width || 1.5) * scale;
      const r = rectView(page, [s.x1, s.y1, s.x2, s.y2]);
      let n;
      if (s.kind === "whiteout" || s.kind === "redact") {
        n = el("rect", { x: r.x, y: r.y, width: r.w, height: r.h,
                         fill: s.kind === "redact" ? (s.color || "#000") : "#fff",
                         // seamless: no outline on the page;
                         // only while it is picked (to move or delete it)
                         stroke: on ? "#0e6a60" : "none", "stroke-width": on ? 2 : 0,
                         "stroke-dasharray": on ? "4 3" : "none" });
      } else if (s.kind === "ink") {
        n = el("path", { d: inkPath(page, s), fill: "none", stroke: s.color || "#0d1f78",
                         "stroke-width": Math.max(1, (s.width || 1.8) * scale),
                         "stroke-linecap": "round", "stroke-linejoin": "round" });
      } else if (s.kind === "rect") {
        n = el("rect", { x: r.x, y: r.y, width: r.w, height: r.h, fill: "none", stroke: color, "stroke-width": w });
      } else if (s.kind === "ellipse") {
        n = el("ellipse", { cx: r.x + r.w / 2, cy: r.y + r.h / 2, rx: r.w / 2, ry: r.h / 2,
                            fill: "none", stroke: color, "stroke-width": w });
      } else if (POLY[s.kind]) {
        const open = poly === s;
        const vs = (s.pts || []).concat(open && s.hover ? [s.hover] : []).map((q) => toView(page, q[0], q[1]));
        n = el(s.kind === "polygon" && !open ? "polygon" : "polyline",
               { points: vs.map((v) => v[0].toFixed(1) + "," + v[1].toFixed(1)).join(" "), fill: "none",
                 stroke: color, "stroke-width": w, "stroke-linejoin": "round", "stroke-linecap": "round" });
      } else if (s.kind === "cloud") {
        n = el("path", { d: svgPath(cloudPath(Math.min(s.x1, s.x2), Math.min(s.y1, s.y2),
                                             Math.max(s.x1, s.x2), Math.max(s.y1, s.y2)), page),
                         fill: "none", stroke: color, "stroke-width": w, "stroke-linejoin": "round" });
      } else if (s.kind === "note") {
        n = el("g", {});
        n.appendChild(el("rect", { x: r.x, y: r.y, width: r.w, height: r.h, rx: 2, fill: "#fff59d",
                                   stroke: "#8d6e00", "stroke-width": 1 }));
        for (let k = 1; k <= 3; k++) {
          n.appendChild(el("line", { x1: r.x + r.w * 0.2, x2: r.x + r.w * 0.8, y1: r.y + r.h * k / 4.2,
                                     y2: r.y + r.h * k / 4.2, stroke: "#8d6e00", "stroke-width": 1 }));
        }
        n.appendChild(Object.assign(el("title", {}), { textContent: s.note || "" }));
      } else if (s.kind === "callout") {
        const c = callout(s);
        const a = toView(page, s.x1, s.y1), b = toView(page, c.knee[0], c.knee[1]);
        const bx = rectView(page, c.box);
        n = el("g", {});
        n.appendChild(el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: color, "stroke-width": w }));
        n.appendChild(el("rect", { x: bx.x, y: bx.y, width: bx.w, height: bx.h, fill: "#fff", stroke: color,
                                   "stroke-width": w }));
        const t = el("text", { x: bx.x + 4 * scale, y: bx.y + bx.h / 2, "dominant-baseline": "middle",
                               "font-size": 10 * scale, "font-family": "Helvetica, Arial, sans-serif", fill: "#111" });
        t.textContent = s.note || "";
        n.appendChild(t);
      } else {
        const a = toView(page, s.x1, s.y1), b = toView(page, s.x2, s.y2);
        n = el("g", {});
        n.appendChild(el("line", { x1: a[0], y1: a[1], x2: b[0], y2: b[1], stroke: color,
                                   "stroke-width": w, "stroke-linecap": "round" }));
        if (s.kind === "arrow") {
          for (const p of arrowHead(s, s.width || 1.5)) {
            const q = toView(page, p.x, p.y);
            n.appendChild(el("line", { x1: b[0], y1: b[1], x2: q[0], y2: q[1], stroke: color,
                                       "stroke-width": w, "stroke-linecap": "round" }));
          }
        }
      }
      if (on && s.kind !== "whiteout" && s.kind !== "redact") {
        svg.appendChild(el("rect", { x: r.x - 4, y: r.y - 4, width: r.w + 8, height: r.h + 8,
                                     fill: "none", stroke: "#0e6a60", "stroke-dasharray": "4 3" }));
      }
      svg.appendChild(n);
    }
    for (const t of edits.texts) {
      if (t.page !== page) continue;
      if (t.orig && !real(t) && sel !== t) continue;
      if (t.orig) {
        const r = rectView(page, t.orig.rect);
        svg.appendChild(el("rect", { x: r.x - 0.5, y: r.y - 0.5, width: r.w + 1, height: r.h + 1, fill: "#fff" }));
      }
      if (!String(t.str || "").trim()) continue;
      if (isScript(t.font) && !scriptFaces) loadScriptFaces(() => draw(page));
      const p = toView(page, t.x, t.y);
      const n = el("text", { x: p[0], y: p[1], fill: t.color || "#000",
                             "font-size": (t.size || 11) * scale,
                             "font-family": cssFamily(t.font),
                             "font-weight": cssWeight(t.font),
                             "white-space": "pre" });
      n.textContent = t.str;
      svg.appendChild(n);
      if (sel === t && !phone()) {
        const bb = textBox(t);
        svg.appendChild(el("rect", { x: bb.x, y: bb.y, width: bb.w, height: bb.h, fill: "none",
                                     stroke: "#0e6a60", "stroke-dasharray": "4 3" }));
      }
    }
    pickBox(page);
    fsTargets(svg, page);
  }

  // where a text sits on the page, in the page's pixels
  function textBox(t) {
    const scale = view(t.page).viewport.scale, p = toView(t.page, t.x, t.y);
    const fs = (t.size || 11) * scale;
    return { x: p[0] - 2, y: p[1] - fs, w: textWidth(t) * scale + 4, h: fs * 1.25 };
  }

  // ---- the words picked on a phone: handles and Edit / Delete -----------
  function pickBox(page) {
    const pv = view(page);
    let box = pv.div.querySelector("#qsWordSel"), menu = pv.div.querySelector("#qsWordMenu");
    const t = sel;
    const want = phone() && t && !("kind" in t) && t.page === page && (tool === "text" || tool === "select") &&
      !(editor && editor.t === t) && String(t.str || "").trim();
    if (!want) {
      if (box) box.remove();
      if (menu) menu.remove();
      return;
    }
    if (!box) {
      // a box left on another page goes
      for (const o of document.querySelectorAll("#qsWordSel,#qsWordMenu")) o.remove();
      box = document.createElement("div");
      box.id = "qsWordSel";
      const grab = document.createElement("div");
      grab.className = "grab";
      box.appendChild(grab);
      for (const c of ["nw", "ne", "sw", "se"]) {
        const h = document.createElement("div");
        h.className = "hd";
        h.dataset.corner = c;
        h.style.left = c[1] === "w" ? "0" : "100%";
        h.style.top = c[0] === "n" ? "0" : "100%";
        box.appendChild(h);
      }
      box.addEventListener("pointerdown", (e) => boxDown(e, box));
      box.addEventListener("pointermove", boxMove);
      box.addEventListener("pointerup", boxUp);
      box.addEventListener("pointercancel", () => { boxDrag = null; });
      // a tap on the box (no drag): type. In the click itself, so an
      // iPhone opens its keyboard
      box.addEventListener("click", (e) => {
        e.stopPropagation();
        if (boxDragged) { boxDragged = false; return; }
        // the click of the very tap that picked the words (the box comes
        // up under the finger) is not a second tap
        if (Date.now() - pickedAt < 400) return;
        if (sel && !("kind" in sel)) openEditor(sel);
      });
      menu = document.createElement("div");
      menu.id = "qsWordMenu";
      const b = (label, title, f) => {
        const n = document.createElement("button");
        n.type = "button";
        n.textContent = label;
        n.title = title;
        n.addEventListener("pointerdown", (e) => e.stopPropagation());
        n.addEventListener("click", (e) => { e.stopPropagation(); f(); });
        menu.appendChild(n);
      };
      b("Edit", "Type new words", () => { if (sel && !("kind" in sel)) openEditor(sel); });
      b("Delete", "Take these words out", deleteSel);
      pv.div.append(box, menu);
    }
    // a little room round the words, and at least 24 px tall, so the
    // corner handles stand clear of the words and of each other
    const r = textBox(t);
    const h = Math.max(24, r.h + 8);
    r.y -= (h - r.h) / 2;
    r.h = h;
    r.x -= 8;
    r.w += 16;
    box.style.left = r.x + "px";
    box.style.top = r.y + "px";
    box.style.width = r.w + "px";
    box.style.height = r.h + "px";
    // the menu above the box (below it at the top of the page), kept on the page
    const W = pv.div.clientWidth, mw = menu.offsetWidth || 150, mh = 44;
    menu.style.left = Math.max(4, Math.min(W - mw - 4, r.x + r.w / 2 - mw / 2)) + "px";
    menu.style.top = (r.y - mh - 22 >= 0 ? r.y - mh - 22 : r.y + r.h + 22) + "px";
  }

  // dragging the box moves the words; a corner changes their size
  let boxDrag = null, boxDragged = false, pickedAt = 0;
  function boxDown(e, box) {
    const t = sel;
    if (!t || "kind" in t || e.target.closest("#qsWordMenu")) return;
    e.preventDefault();
    e.stopPropagation();
    box.setPointerCapture && box.setPointerCapture(e.pointerId);
    const h = e.target.closest(".hd");
    const r = box.getBoundingClientRect();
    boxDrag = { t, corner: h ? h.dataset.corner : null, at: [e.clientX, e.clientY], moved: false,
                svg: layer(t.page), last: null, size: t.size || 11, x: t.x,
                left: r.left, right: r.right, w: textWidth(t) * view(t.page).viewport.scale };
    boxDrag.pad = r.width - boxDrag.w;           // the room round the words
    boxDrag.last = toPdf(t.page, boxDrag.svg, e);
    boxDragged = false;
  }

  function boxMove(e) {
    const d = boxDrag;
    if (!d) return;
    e.preventDefault();
    boxTo(d, e);
  }

  function boxTo(d, e) {
    if (!d.moved && Math.hypot(e.clientX - d.at[0], e.clientY - d.at[1]) < 6) return;
    d.moved = true;
    const t = d.t, scale = view(t.page).viewport.scale;
    if (!d.corner) {
      const p = toPdf(t.page, d.svg, e);
      t.x += p[0] - d.last[0];
      t.y += p[1] - d.last[1];
      d.last = p;
    } else {
      // the opposite side stays put; the width the finger gives sets the size
      const west = d.corner[1] === "w";
      const w = Math.max(8, (west ? d.right - e.clientX : e.clientX - d.left) - d.pad);
      const size = Math.max(4, Math.min(200, Math.round(d.size * w / Math.max(4, d.w) * 2) / 2));
      t.size = size;
      if (west && !view(t.page).viewport.rotation) {
        t.x = d.x + (d.w - textWidth(t) * scale) / scale;
      }
      document.getElementById("qsEditSize").value = size;
    }
    draw(t.page);
  }

  function boxUp(e) {
    const d = boxDrag;
    boxDrag = null;
    if (!d) return;
    e.stopPropagation();
    boxTo(d, e);                // up to where the finger lifted
    if (d.moved) {
      boxDragged = true;
      // the click that follows a drag is not a tap
      setTimeout(() => { boxDragged = false; }, 400);
      draw(d.t.page);
      changed();
    }
  }

  function drawAll() {
    if (!app || !app.pdfViewer) return;
    for (let i = 0; i < app.pdfViewer.pagesCount; i++) {
      const pv = view(i);
      if (pv && pv.div && pv.viewport) draw(i);
    }
  }

  let measureCtx = null;
  function textWidth(t) {
    measureCtx = measureCtx || document.createElement("canvas").getContext("2d");
    measureCtx.font = (/Bold/.test(t.font) ? "700 " : "") + "100px " + cssFamily(t.font);
    return measureCtx.measureText(t.str || "").width / 100 * (t.size || 11);
  }

  // ---- the PDF's own words ---------------------------------------------
  async function words(page) {
    if (textCache.has(page)) return textCache.get(page);
    const p = await app.pdfDocument.getPage(page + 1);
    const tc = await p.getTextContent();
    const out = [];
    for (const it of tc.items) {
      if (!it.str || !it.str.trim() || !it.transform) continue;
      const [a, b, c, d, e, f] = it.transform;
      const h = Math.hypot(c, d) || Math.hypot(a, b) || 10;
      const w = it.width || h * it.str.length * 0.5;
      // which way the words run in the PDF's own axes: on a sheet stored
      // on its side (turned 90, 180 or 270 to read), words that read
      // across the screen run up, left or down the page
      const angle = textAngle(a, b);
      out.push({ str: it.str, size: h, x: e, y: f, angle, rect: textRect(e, f, w, h, angle) });
    }
    textCache.set(page, out);
    return out;
  }

  // the angle (0, 90, 180 or 270) a run of text runs at in user space
  function textAngle(a, b) {
    const deg = Math.atan2(b, a) * 180 / Math.PI;
    return ((Math.round(deg / 90) * 90) % 360 + 360) % 360;
  }

  // the box round words starting at (x, y) on their baseline, w long and h
  // high, running at `angle`: a little below the baseline to the cap height
  function textRect(x, y, w, h, angle) {
    const r = (angle || 0) * Math.PI / 180;
    const ux = Math.cos(r), uy = Math.sin(r), nx = -uy, ny = ux;
    const xs = [], ys = [];
    for (const [s, t] of [[0, -0.25], [w, -0.25], [0, 0.9], [w, 0.9]]) {
      xs.push(x + ux * s + nx * t * h);
      ys.push(y + uy * s + ny * t * h);
    }
    return [Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys)];
  }

  // the words under p; with reach (a finger), else the nearest within it
  function wordAt(list, p, reach) {
    let best = null, area = Infinity;
    for (const w of list) {
      const r = w.rect;
      if (p[0] >= r[0] - 1 && p[0] <= r[2] + 1 && p[1] >= r[1] - 1 && p[1] <= r[3] + 1) {
        const a = (r[2] - r[0]) * (r[3] - r[1]);
        if (a < area) { best = w; area = a; }
      }
    }
    if (best || !reach) return best;
    let near = Infinity;
    for (const w of list) {
      const r = w.rect;
      const dx = Math.max(r[0] - p[0], 0, p[0] - r[2]), dy = Math.max(r[1] - p[1], 0, p[1] - r[3]);
      const dist = Math.hypot(dx, dy);
      if (dist <= reach && dist < near) { best = w; near = dist; }
    }
    return best;
  }

  function textAt(page, p, reach) {
    const m = reach || 0;
    for (let i = edits.texts.length - 1; i >= 0; i--) {
      const t = edits.texts[i];
      if (t.page !== page || !String(t.str || "").trim()) continue;
      const w = textWidth(t), h = t.size || 11;
      if (p[0] >= t.x - 2 - m && p[0] <= t.x + w + 2 + m && p[1] >= t.y - h * 0.3 - m && p[1] <= t.y + h + m) return t;
    }
    return null;
  }

  function shapeAt(page, p) {
    const tol = 6 / view(page).viewport.scale;
    for (let i = edits.shapes.length - 1; i >= 0; i--) {
      const s = edits.shapes[i];
      if (s.page !== page) continue;
      const x0 = Math.min(s.x1, s.x2) - tol, x1 = Math.max(s.x1, s.x2) + tol;
      const y0 = Math.min(s.y1, s.y2) - tol, y1 = Math.max(s.y1, s.y2) + tol;
      if (p[0] >= x0 && p[0] <= x1 && p[1] >= y0 && p[1] <= y1) return s;
    }
    return null;
  }

  // ---- pointer -----------------------------------------------------------
  let drag = null;

  // a new shape in the edit bar's colour (or a Tool Chest tool's), at p
  function newShape(page, kind, p) {
    const s = { id: nextId++, page, kind, x1: p[0], y1: p[1], x2: p[0], y2: p[1],
                // Redact takes the edit bar colour (Dec 2: not only black)
                color: kind === "whiteout" ? "" : kind === "redact" ? currentColor() :
                  document.getElementById("qsEditColor").value === "#000000" ? "#d32f2f" :
                    document.getElementById("qsEditColor").value,
                width: chestTool && chestTool.kind === kind && chestTool.width ? chestTool.width : 1.5 };
    if (chestTool && chestTool.kind === kind && chestTool.subject) s.subj = chestTool.subject;
    return s;
  }

  // Polygon and Polyline (Dec 22, as the desktop's): a tap at each corner;
  // a polygon closes on a tap at its first corner, and either ends on a
  // double tap, Enter or another tool. Corners in PDF points (s.pts).
  const POLY = { polygon: 3, polyline: 2 };     // the fewest corners it takes
  let poly = null, lastTap = null;
  function polyBox(s) {
    const xs = s.pts.map((q) => q[0]), ys = s.pts.map((q) => q[1]);
    s.x1 = Math.min(...xs); s.x2 = Math.max(...xs); s.y1 = Math.min(...ys); s.y2 = Math.max(...ys);
  }
  function shiftPts(t, dx, dy) {
    if (Array.isArray(t.pts)) t.pts = t.pts.map((q) => [q[0] + dx, q[1] + dy]);
  }
  function polyTap(page, p) {
    const now = Date.now(), sc = view(page).viewport.scale;
    const near = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]) * sc < 12;
    if (poly && poly.page !== page) finishPoly();
    if (!poly) {
      const s = newShape(page, tool, p);
      s.pts = [p];
      edits.shapes.push(s);
      poly = sel = s;
      lastTap = [now, p];
      draw(page);
      return;
    }
    const dbl = lastTap && now - lastTap[0] < 400 && near(p, lastTap[1]);
    if (dbl || (poly.kind === "polygon" && poly.pts.length >= 3 && near(p, poly.pts[0]))) {
      finishPoly();
      return;
    }
    poly.pts.push(p);
    polyBox(poly);
    lastTap = [now, p];
    draw(page);
  }
  function finishPoly() {
    const s = poly;
    poly = null;
    lastTap = null;
    if (!s) return;
    delete s.hover;
    if (s.pts.length < POLY[s.kind]) {
      const i = edits.shapes.indexOf(s);
      if (i >= 0) edits.shapes.splice(i, 1);
      if (sel === s) sel = null;
    } else {
      polyBox(s);
      changed();
    }
    draw(s.page);
  }

  function down(e, page, svg) {
    if (!tool) return;
    if (isFs(tool)) return;            // Fill & Sign: a click places (fsClick)
    // a phone with Text: a tap picks, a swipe scrolls (nothing moves here)
    if (tool === "text" && phone()) {
      drag = { mode: "tap", page, start: toPdf(page, svg, e), at: [e.clientX, e.clientY], moved: false };
      return;
    }
    e.preventDefault();
    e.stopPropagation();
    const p = toPdf(page, svg, e);
    svg.setPointerCapture && svg.setPointerCapture(e.pointerId);
    if (POLY[tool]) { polyTap(page, p); return; }
    if (["whiteout", "redact", "rect", "ellipse", "line", "arrow", "cloud", "callout", "note"].includes(tool)) {
      const s = newShape(page, tool, p);
      edits.shapes.push(s);
      drag = { mode: "new", s, page, start: p };
      sel = s;
      draw(page);
      return;
    }
    closeEditor(true);
    const t = textAt(page, p);
    const s = tool === "select" ? shapeAt(page, p) : null;
    const target = t || s;
    const d = { mode: "press", page, start: p, target, moved: false, at: [e.clientX, e.clientY] };
    drag = d;
    if (target) { sel = target; draw(page); }
    // Text: pressing on the PDF's own words gets them ready to drag
    else if (tool === "text") {
      prepareWord(page, p).then((w) => { if (w && drag === d) d.pending = w; });
    }
  }

  function move(e, page, svg) {
    if (poly && poly.page === page && !drag) {
      poly.hover = toPdf(page, svg, e);
      draw(page);
      return;
    }
    if (!drag || drag.page !== page) return;
    if (drag.mode === "place") return;
    if (drag.mode === "resize") { resize(drag, e); draw(page); return; }
    if (drag.mode === "tap") {
      if (Math.hypot(e.clientX - drag.at[0], e.clientY - drag.at[1]) > 8) drag.moved = true;
      return;
    }
    const p = toPdf(page, svg, e);
    if (drag.mode === "new") {
      drag.s.x2 = p[0]; drag.s.y2 = p[1];
      draw(page);
      return;
    }
    if (Math.hypot(e.clientX - drag.at[0], e.clientY - drag.at[1]) < 5 && !drag.moved) return;
    drag.moved = true;
    // dragging the PDF's own words: they become a changed text (as soon
    // as they have been read; the whole drag counts from the press)
    if (!drag.target && tool === "text" && drag.pending) drag.target = drag.pending;
    const t = drag.target;
    if (!t) return;
    const dx = p[0] - drag.start[0], dy = p[1] - drag.start[1];
    drag.start = p;
    if ("kind" in t) { t.x1 += dx; t.x2 += dx; t.y1 += dy; t.y2 += dy; shiftPts(t, dx, dy); }
    else { t.x += dx; t.y += dy; }
    draw(page);
  }

  async function up(e, page, svg) {
    if (!drag || drag.page !== page) return;
    const d = drag;
    drag = null;
    if (d.mode === "resize") { lastFsDrag = Date.now(); draw(page); changed(); return; }
    if (d.fs) lastFsDrag = Date.now();
    if (d.mode === "tap") {
      if (!d.moved) await phoneTap(page, d.start);
      return;
    }
    if (d.mode === "new") {
      const s = d.s;
      if (s.kind === "note") { s.x2 = s.x1 + 20; s.y1 -= 20; s.y2 = s.y1 + 20; }
      else if (Math.abs(s.x2 - s.x1) < 2 && Math.abs(s.y2 - s.y1) < 2) {
        if (s.kind === "line" || s.kind === "arrow") { s.x2 += 40; s.y2 += 0; }
        else if (s.kind === "callout") { s.x2 += 60; s.y2 += 40; }
        else { s.x2 += 60; s.y1 -= 20; }
      }
      if (WORDED[s.kind]) {
        const said = window.prompt(s.kind === "note" ? "The note:" : "The callout's words:", s.note || "");
        if (said === null || !said.trim()) {
          edits.shapes.splice(edits.shapes.indexOf(s), 1);
          sel = null;
          draw(page);
          return;
        }
        s.note = said.trim();
      }
      // a white-out (or redaction) is seamless as soon as it's drawn;
      // Select picks it again to move or delete it
      if (s.kind === "whiteout" || s.kind === "redact") sel = null;
      draw(page);
      changed();
      return;
    }
    if (d.moved) {
      // the last bit of the drag, up to where the finger lifted
      if (!d.target && d.pending) d.target = d.pending;
      if (d.target) {
        const p = toPdf(page, svg, e);
        const dx = p[0] - d.start[0], dy = p[1] - d.start[1];
        const t = d.target;
        if ("kind" in t) { t.x1 += dx; t.x2 += dx; t.y1 += dy; t.y2 += dy; shiftPts(t, dx, dy); }
        else { t.x += dx; t.y += dy; }
        sel = t;
        draw(page);
      }
      changed();
      return;
    }
    // Fill & Sign: a tap picks what was placed (its corner and x show); a
    // second tap on a picked text opens it to change
    if (d.fs) {
      // (opened in the click that follows, so an iPad or iPhone shows its
      // keyboard; the box stays put until then)
      if (d.was && d.target && !("kind" in d.target)) { fsEditNext = d.target; return; }
      draw(page);
      return;
    }
    if (tool !== "text") { draw(page); return; }
    // a tap with Text: change a changed text, the PDF's own words, or add
    if (d.target && !("kind" in d.target)) return openEditor(d.target);
    // (the words already read, when they are: no wait before the box opens)
    const list = textCache.get(page) || await words(page);
    const w = wordAt(list, d.start);
    if (w) {
      const t = textFor(page, w);
      sel = t;
      return openEditor(t);
    }
    newText(page, d.start);
  }

  function newText(page, p) {
    const t = { id: nextId++, page, orig: null, x: p[0], y: p[1], str: "", angle: pageTurn(page),
                size: parseFloat(document.getElementById("qsEditSize").value) || 11,
                font: currentFont(), color: currentColor() };
    edits.texts.push(t);
    sel = t;
    openEditor(t);
  }

  // the changed text for the PDF's own words (made the first time)
  function textFor(page, w) {
    let t = edits.texts.find((x) => x.page === page && x.orig && x.orig.rect.join() === w.rect.join());
    if (!t) {
      t = { id: nextId++, page, orig: { rect: w.rect, str: w.str }, x: w.x, y: w.y, str: w.str,
            angle: w.angle || 0,
            size: Math.round(w.size * 10) / 10, font: currentFont(), color: currentColor() };
      t.base = { str: t.str, x: t.x, y: t.y, size: t.size, font: t.font, color: t.color };
      edits.texts.push(t);
    }
    return t;
  }

  // a tap with Text on a phone: words (or a changed text) near the finger
  // are picked, with handles; a tap away lets them go; a tap on empty
  // paper with nothing picked adds text
  async function phoneTap(page, p) {
    const reach = 12 / view(page).viewport.scale;      // a finger's width, in the PDF's units
    let t = textAt(page, p, reach);
    if (!t) {
      const list = textCache.get(page) || await words(page);
      const w = wordAt(list, p, reach);
      if (w) t = textFor(page, w);
    }
    const was = sel;
    if (t) {
      if (sel !== t) pickedAt = Date.now();
      sel = t;
      showStyle(t);
    } else if (was) {
      sel = null;
    } else {
      return newText(page, p);
    }
    if (was && was.page !== page) draw(was.page);
    draw(page);
  }

  // Dragging the PDF's own words (not changed yet) with Text moves them:
  // pressing on them makes the changed text ready to drag
  async function prepareWord(page, p) {
    const w = wordAt(await words(page), p);
    return w ? textFor(page, w) : null;
  }

  // ---- Fill & Sign (its bar and the signature pad are in web-sign.js) --
  // tools: "fs" (on, nothing picked: what was placed can be dragged,
  // resized or deleted and the page scrolls), "fs_signature",
  // "fs_initials", "fs_text", "fs_check", "fs_date" (a tap places one)
  function isFs(t) { return typeof t === "string" && /^fs(_|$)/.test(t); }
  function fsItem(x) { return !!x && ("kind" in x ? x.kind === "ink" : !!x.fs); }
  const CHECK = { w: 1, h: 0.8, strokes: [[[0, 0.42], [0.36, 0.8], [1, 0]]] };

  function inkPath(page, s) {
    let d = "";
    for (const st of inkPoints(s)) {
      st.forEach((q, i) => {
        const v = toView(page, q[0], q[1]);
        d += (i ? "L" : "M") + v[0].toFixed(1) + " " + v[1].toFixed(1);
      });
      if (st.length === 1) d += "l0.01 0";
    }
    return d;
  }

  // an item's box as seen (view pixels)
  function boxOf(x) {
    if ("kind" in x) return rectView(x.page, [x.x1, x.y1, x.x2, x.y2]);
    const scale = view(x.page).viewport.scale, p = toView(x.page, x.x, x.y);
    const h = (x.size || 11) * scale;
    return { x: p[0] - 2, y: p[1] - h, w: Math.max(textWidth(x) * scale, 12) + 4, h: h * 1.25 };
  }

  // in Fill & Sign, each placed item takes a finger; the picked one has a
  // corner to resize it and an x to delete it (44 px to touch)
  function fsTargets(svg, page) {
    const fs = isFs(tool);
    const hits = [];                    // [x, y, w, h, kind, id]
    if (fs) {
      for (const x of [...edits.shapes, ...edits.texts]) {
        if (x.page !== page || !fsItem(x) || (!("kind" in x) && !String(x.str || "").trim())) continue;
        const b = boxOf(x), pad = 6;
        hits.push([b.x - pad, b.y - pad, b.w + pad * 2, b.h + pad * 2, "item", x.id]);
      }
    }
    const handles = sel && sel.page === page && fsItem(sel) && (fs || tool === "select") &&
      !(editor && editor.t === sel);
    if (handles) {
      const b = boxOf(sel);
      const rx = b.x + b.w + 10, by = b.y + b.h + 10, ty = b.y - 10;
      svg.appendChild(el("circle", { cx: rx, cy: ty, r: 11, fill: "#c62828", "pointer-events": "none" }));
      svg.appendChild(el("path", { d: `M${rx - 4} ${ty - 4}L${rx + 4} ${ty + 4}M${rx + 4} ${ty - 4}L${rx - 4} ${ty + 4}`,
                                   stroke: "#fff", "stroke-width": 2, "stroke-linecap": "round", "pointer-events": "none" }));
      svg.appendChild(el("circle", { cx: rx, cy: by, r: 9, fill: "#fff", stroke: "#0e6a60", "stroke-width": 2.5,
                                     "pointer-events": "none" }));
      hits.push([rx - 22, ty - 22, 44, 44, "delete", sel.id], [rx - 22, by - 22, 44, 44, "resize", sel.id]);
    }
    fsHits(page, svg, hits);
  }

  // the boxes a finger takes. Not rebuilt during a drag: the box the
  // finger came down on keeps it to the end (Safari sends the rest of a
  // touch to the element it started on)
  function fsHits(page, svg, hits) {
    const pv = view(page);
    let box = pv.div.querySelector(".qsFsHits");
    if (!hits.length) { if (box) box.remove(); return; }
    if (drag && drag.page === page && drag.fs) return;
    if (!box) {
      box = document.createElement("div");
      box.className = "qsFsHits";
      pv.div.appendChild(box);
    }
    box.textContent = "";
    for (const [x, y, w, h, kind, id] of hits) {
      const d = document.createElement("div");
      d.className = "qsFsItem" + (kind === "resize" ? " qsFsHandle" : kind === "delete" ? " qsFsDel" : "");
      d.dataset.fs = kind;
      d.dataset.id = id;
      d.style.cssText = `left:${x}px;top:${y}px;width:${w}px;height:${h}px`;
      if (kind === "delete") {
        d.title = "Delete";
        d.addEventListener("pointerdown", (e) => { e.stopPropagation(); });
        d.addEventListener("click", (e) => { e.stopPropagation(); lastFsDrag = Date.now(); deleteSel(); });
      } else {
        d.addEventListener("pointerdown", (e) => fsDown(e, page, svg, kind, d));
        d.addEventListener("pointermove", (e) => move(e, page, svg));
        d.addEventListener("pointerup", (e) => up(e, page, svg));
        d.addEventListener("pointercancel", () => {
          if (drag && drag.fs) { drag = null; lastFsDrag = Date.now(); draw(page); }
        });
        d.addEventListener("click", (e) => {
          e.stopPropagation();
          const t = fsEditNext;
          fsEditNext = null;
          if (t && t.id === id) openEditor(t);
        });
      }
      box.appendChild(d);
    }
  }

  let lastFsDrag = 0, fsEditNext = null;

  // a tap with a Fill & Sign tool picked: put it there
  function fsClick(e, page, svg) {
    if (!isFs(tool) || tool === "fs" || drag) return;
    // (a click right as a drag or a resize ends is no tap; the drag's own
    // click goes to its box, which keeps it)
    if (Date.now() - lastFsDrag < 250) return;
    const r = svg.getBoundingClientRect();
    const v = [e.clientX - r.left, e.clientY - r.top];
    e.stopPropagation();
    place(tool, page, view(page).viewport.convertToPdfPoint(v[0], v[1]), v);
  }

  function fsDown(e, page, svg, hit, node) {
    e.stopPropagation();
    e.preventDefault();
    const p = toPdf(page, svg, e);
    const at = [e.clientX, e.clientY];
    // the box the finger came down on keeps it (its moves and lift)
    try { node.setPointerCapture(e.pointerId); } catch (x) { /* already gone */ }
    if (hit === "resize" && sel) {
      const b = boxOf(sel);
      drag = { mode: "resize", page, target: sel, at, box: b, fs: true,
               anchor: view(page).viewport.convertToPdfPoint(b.x, b.y),
               base: { x1: sel.x1, y1: sel.y1, x2: sel.x2, y2: sel.y2, x: sel.x, y: sel.y, size: sel.size } };
      return;
    }
    const id = Number(node.dataset.id);
    const target = edits.shapes.find((s) => s.id === id) || edits.texts.find((t) => t.id === id);
    if (!target) return;
    if (!editor || editor.t !== target) closeEditor(true);
    const was = sel === target;
    sel = target;
    drag = { mode: "press", page, start: p, target, moved: false, at, fs: true, was };
    draw(page);
  }

  // the corner dragged: the item grows or shrinks from its top-left corner
  // as seen, keeping its shape
  function resize(d, e) {
    // how far the finger went along the box's diagonal
    const b = d.box, dx = e.clientX - d.at[0], dy = e.clientY - d.at[1];
    const f = Math.min(8, Math.max(0.25, 1 + (dx * b.w + dy * b.h) / (b.w * b.w + b.h * b.h)));
    const A = d.anchor, o = d.base, t = d.target;
    const at = (v, a) => a + (v - a) * f;
    if ("kind" in t) {
      t.x1 = at(o.x1, A[0]); t.x2 = at(o.x2, A[0]); t.y1 = at(o.y1, A[1]); t.y2 = at(o.y2, A[1]);
    } else {
      t.x = at(o.x, A[0]); t.y = at(o.y, A[1]);
      t.size = Math.max(4, Math.round(o.size * f * 10) / 10);
    }
  }

  function today() {
    const d = new Date(), z = (n) => String(n).padStart(2, "0");
    return z(d.getMonth() + 1) + "/" + z(d.getDate()) + "/" + d.getFullYear();   // as the desktop writes it
  }

  // a tap with a Fill & Sign tool: the item, centred where the finger was
  async function place(kind, page, p, v) {
    closeEditor(true);
    if (kind === "fs_text" || kind === "fs_date") {
      const size = kind === "fs_date" ? 11 : parseFloat(document.getElementById("qsEditSize").value) || 11;
      const down = belowBy(page, size * 0.35);
      const t = { id: nextId++, page, orig: null, x: p[0] + down[0], y: p[1] + down[1], angle: pageTurn(page),
                  str: kind === "fs_date" ? today() : "", size, font: "Helvetica", color: "#000000", fs: true };
      edits.texts.push(t);
      sel = t;
      if (kind === "fs_text") openEditor(t);
      else draw(page);
      changed();
      return;
    }
    let data = CHECK;
    if (kind !== "fs_check") {
      const which = kind === "fs_initials" ? "initials" : "signature";
      data = window.QSSign ? await window.QSSign.get(which) : null;
      if (!data || !data.strokes || !data.strokes.length) return;
    }
    const vp = view(page).viewport;
    // the desktop's sizes, in points: a signature 150 wide (at most 50
    // high), initials 50 (30), a check mark 12
    const [W, H] = { fs_signature: [150, 50], fs_initials: [50, 30], fs_check: [12, 12] }[kind];
    const dw = Math.max(data.w, 0.02), dh = Math.max(data.h, 0.02);
    let w = W, h = W * dh / dw;
    if (h > H) { w = w * H / h; h = H; }
    const vw = w * vp.scale, vh = h * vp.scale, x0 = v[0] - vw / 2, y0 = v[1] - vh / 2;
    const c1 = vp.convertToPdfPoint(x0, y0), c2 = vp.convertToPdfPoint(x0 + vw, y0 + vh);
    const x1 = Math.min(c1[0], c2[0]), x2 = Math.max(c1[0], c2[0]);
    const y1 = Math.min(c1[1], c2[1]), y2 = Math.max(c1[1], c2[1]);
    const r4 = (n) => Math.round(n * 10000) / 10000;
    const strokes = data.strokes.map((st) => st.map(([a, b]) => {
      const q = vp.convertToPdfPoint(x0 + a / dw * vw, y0 + b / dh * vh);
      return [r4((q[0] - x1) / (x2 - x1)), r4((q[1] - y1) / (y2 - y1))];
    }));
    const s = { id: nextId++, page, kind: "ink", what: kind.slice(3), x1, y1, x2, y2, strokes,
                color: kind === "fs_check" ? "#000000" : "#0d1f78", width: kind === "fs_check" ? 2 : 1.8 };
    edits.shapes.push(s);
    sel = s;
    // a signature or initials go on once; the other tools stay picked for
    // the next box on the form
    if (kind === "fs_signature" || kind === "fs_initials") setTool("fs", true);
    else draw(page);
    changed();
  }

  function currentFont() { return document.getElementById("qsEditFont").value; }
  function currentColor() { return document.getElementById("qsEditColor").value; }

  function applyStyle() {
    if (!sel) return;
    if ("kind" in sel) {
      if (sel.kind !== "whiteout") sel.color = currentColor();
    } else {
      sel.font = currentFont();
      sel.color = currentColor();
      sel.size = parseFloat(document.getElementById("qsEditSize").value) || sel.size;
      if (editor) styleEditor(sel);
      if (isScript(sel.font)) {               // shown in it once it's loaded
        const t = sel;
        loadScriptFaces(() => { draw(t.page); if (editor && sel === t) styleEditor(t); });
      }
    }
    draw(sel.page);
    changed();
  }

  function deleteSel() {
    if (!sel) return say("Pick a changed text or a shape first.");
    if ("kind" in sel) {
      edits.shapes = edits.shapes.filter((s) => s !== sel);
    } else if (sel.orig) {
      sel.str = "";                     // the PDF's own words: taken out
    } else {
      edits.texts = edits.texts.filter((t) => t !== sel);
    }
    const page = sel.page;
    sel = null;
    closeEditor(false);
    draw(page);
    changed();
  }

  // ---- the text box ------------------------------------------------------
  function openEditor(t) {
    closeEditor(true);
    const pv = view(t.page);
    const box = document.createElement("input");
    box.type = "text";
    box.id = "qsTextBox";
    box.value = t.str;
    box.spellcheck = false;
    editor = { box, t };
    styleEditor(t);
    showStyle(t);
    box.addEventListener("keydown", (e) => {
      e.stopPropagation();
      if (e.key === "Enter") { e.preventDefault(); closeEditor(true); }
      if (e.key === "Escape") { e.preventDefault(); closeEditor(false); }
    });
    box.addEventListener("input", () => { t.str = box.value; draw(t.page); });
    box.addEventListener("blur", () => setTimeout(() => {
      if (editor && editor.box === box && !box.matches(":focus")) closeEditor(true);
    }, 150));
    pv.div.appendChild(box);
    box.focus();
    box.select();
    draw(t.page);
  }

  function styleEditor(t) {
    if (!editor) return;
    const scale = view(t.page).viewport.scale;
    const p = toView(t.page, t.x, t.y);
    let fs = (t.size || 11) * scale;
    const b = editor.box;
    let left = p[0] - 3, width = Math.max(60, textWidth(t) * scale + fs * 2);
    if (phone()) {
      // on a phone the box is never smaller than 16 px type (readable, and
      // an iPhone doesn't zoom the page to it), right where the words are,
      // and on the page
      const k = Math.max(1, 16 / fs);
      fs *= k;
      const W = view(t.page).div.clientWidth;
      width = Math.min(W - 8, Math.max(160, textWidth(t) * scale * k + fs * 2));
      left = Math.max(4, Math.min(W - width - 4, left));
    }
    b.style.left = left + "px";
    b.style.top = (p[1] - fs * 1.05) + "px";
    b.style.fontSize = fs + "px";
    b.style.height = (fs * 1.3) + "px";
    b.style.width = width + "px";
    b.style.color = t.color || "#000";
    b.style.fontFamily = cssFamily(t.font);
    b.style.fontWeight = cssWeight(t.font);
  }

  function closeEditor(keep) {
    if (!editor) return;
    const { box, t } = editor;
    editor = null;
    if (!keep) {
      if (!t.orig && !String(t.str || "").trim()) edits.texts = edits.texts.filter((x) => x !== t);
    } else {
      t.str = box.value;
      if (!t.orig && !t.str.trim()) edits.texts = edits.texts.filter((x) => x !== t);
      // a changed text that is back to the PDF's own words and place: no edit
      if (t.orig && t.str === t.orig.str && !t.movedOrStyled) {
        // kept: it may have a new font or colour; harmless
      }
    }
    box.remove();
    draw(t.page);
    changed();
  }

  // ---- undo and redo ------------------------------------------------------
  // (Dec 10: the phone and tablet had none.) One list, in the order things
  // were done, of three kinds of step:
  //   e  an edit made here (text, shape, white-out, redaction box, a
  //      signature or filled text): the edits as they were before it
  //   p  a step of PDF.js's own tools (Draw, Highlight, Image), undone by
  //      PDF.js itself
  //   d  a change to the whole PDF (Pages' Apply, a moved page, a stamp,
  //      OCR...): the PDF, the edits and the takeoff as they were before
  // changed() is called after every edit; it notes the step when the
  // edits really differ from what was last seen.
  const hist = { undo: [], redo: [], last: "", busy: false, ui: null, pdfjsCan: false, pdfjsRedo: false };
  const KEEP_STEPS = 200;
  // (words of the PDF that were only picked, not changed, are no edit)
  function snap() { return JSON.stringify({ texts: edits.texts.filter(real), shapes: edits.shapes }); }
  hist.last = snap();
  // copies of the whole PDF kept for Undo: less on a phone or tablet
  function keepBytes() {
    const coarse = typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;
    return (coarse ? 64 : 160) * 1024 * 1024;
  }
  function trimHist() {
    for (const list of [hist.undo, hist.redo]) {
      while (list.length > KEEP_STEPS) list.shift();
      // the newest whole-PDF copies are kept; a step older than a copy
      // that had to go can't be reached, so the list starts after it
      let total = 0;
      for (let i = list.length - 1; i >= 0; i--) {
        if (list[i].k !== "d") continue;
        total += list[i].bytes.length;
        if (total > keepBytes()) { list.splice(0, i + 1); break; }
      }
    }
  }
  function note(entry) {
    hist.undo.push(entry);
    hist.redo.length = 0;
    trimHist();
    showHist();
  }
  function changed() {
    if (hist.busy) return;
    const cur = snap();
    if (cur === hist.last) return;
    note({ k: "e", state: hist.last });
    hist.last = cur;
  }
  function putEdits(text) {
    const d = JSON.parse(text);
    edits.texts = d.texts || [];
    edits.shapes = d.shapes || [];
    hist.last = snap();
    sel = null;
    drag = null;
    boxDrag = null;
    fsEditNext = null;
    for (const t of edits.texts.concat(edits.shapes)) if (t.id >= nextId) nextId = t.id + 1;
    drawAll();
  }
  function showHist() {
    const can = { qsEditUndo: QSEdit.canUndo(), qsEditRedo: QSEdit.canRedo(),
                  qsSignUndo: QSEdit.canUndo(), qsSignRedo: QSEdit.canRedo() };
    for (const [id, ok] of Object.entries(can)) {
      const b = document.getElementById(id);
      if (b) { b.disabled = !ok; b.setAttribute("aria-disabled", ok ? "false" : "true"); }
    }
    document.dispatchEvent(new CustomEvent("qsedithistory", { detail: { undo: can.qsEditUndo, redo: can.qsEditRedo } }));
  }
  // the PDF as it is now with PDF.js's own drawings in it, the edits and
  // the takeoff: what a whole-PDF step goes back to
  async function docState(what) {
    const doc = app.pdfDocument;
    finishDrawing();
    const bytes = doc.annotationStorage.size > 0 ? await doc.saveDocument() : await doc.getData();
    return { k: "d", what: what || "the change to the PDF", bytes, state: snap(), page: app.page,
             takeoff: takeoffNow() };
  }
  async function putDoc(d) {
    await reload(d.bytes.slice(), null, true);
    if (d.takeoff && window.QSTakeoff && window.QSTakeoff.restore) window.QSTakeoff.restore(d.takeoff);
    putEdits(d.state);
    if (d.page && app.pdfDocument && d.page <= app.pdfDocument.numPages) app.page = d.page;
  }
  function dropPdfjs() {
    for (const list of [hist.undo, hist.redo]) {
      for (let i = list.length - 1; i >= 0; i--) if (list[i].k === "p") list.splice(i, 1);
    }
  }
  function takeoffNow() {
    return window.QSTakeoff && window.QSTakeoff.snapshot ? window.QSTakeoff.snapshot() : null;
  }
  // PDF.js's steps that no longer exist (it joins some, and drops them
  // all when the PDF is loaded again) are passed over
  function usable(list, pdfjsHas) {
    while (list.length && list[list.length - 1].k === "p" && !pdfjsHas()) list.pop();
    return list.length ? list[list.length - 1] : null;
  }
  async function step(back) {
    if (hist.busy || !app || !app.pdfDocument) return false;
    closeEditor(true);
    changed();                          // anything not noted yet is its own step
    const from = back ? hist.undo : hist.redo, to = back ? hist.redo : hist.undo;
    const e = usable(from, () => (back ? hist.pdfjsCan : hist.pdfjsRedo));
    if (!e) { showHist(); say(back ? "Nothing to undo." : "Nothing to redo."); return false; }
    hist.busy = true;
    try {
      let told = back ? "Undone." : "Redone.";
      if (e.k === "e") {
        to.push({ k: "e", state: snap() });
        putEdits(e.state);
      } else if (e.k === "p") {
        to.push(Object.assign({}, e));
        for (let i = 0; i < (e.n || 1); i++) { if (back) hist.ui.undo(); else hist.ui.redo(); }
      } else {
        const now = await docState(e.what);
        await putDoc(e);
        // PDF.js starts over with the PDF: its own steps are gone
        dropPdfjs();
        to.push(now);
        told = (back ? "Undone: " : "Redone: ") + e.what + ".";
      }
      from.splice(from.indexOf(e), 1);
      trimHist();
      say(told);
      if (window.QSWeb && window.QSWeb.tell && e.k === "d") window.QSWeb.tell(told);
      return true;
    } catch (err) {
      console.error("undo:", err);
      say("That step couldn't be " + (back ? "undone" : "redone") + ": " + (err && err.message));
      return false;
    } finally {
      hist.busy = false;
      showHist();
    }
  }
  // a Tool Chest markup tool (web-tools.js): the edit tools open with its
  // kind and colour, and what is drawn carries its width and subject
  QSEdit.useTool = (kind, t) => {
    if (!app || !document.getElementById("qsEditBar")) return false;
    if (!document.body.classList.contains("qsEditing")) {
      const b = document.getElementById("qsWebEdit");
      if (b) b.click(); else document.body.classList.add("qsEditing");
    }
    const c = t && Array.isArray(t.color) && t.color.length === 3 ? t.color : null;
    if (c) {
      document.getElementById("qsEditColor").value = "#" + c.map((v) =>
        Math.round(Math.max(0, Math.min(1, Number(v) || 0)) * 255).toString(16).padStart(2, "0")).join("");
    }
    const w = t && Number(t.width) > 0 && Number(t.width) <= 20 ? Number(t.width) : 0;
    const chest = { kind, width: w, subject: (t && (t.subject || t.name)) || "" };
    // a pen or highlight tool: PDF.js's own Draw and Highlight (the editing
    // tools draw neither), set to the tool's colour and thickness
    const mode = PDFJS_MODE[kind];
    if (mode) {
      setTool(null, false, chest);
      const hex = document.getElementById("qsEditColor").value;
      const P = window.pdfjsLib && window.pdfjsLib.AnnotationEditorParamsType || PARAMS;
      app.eventBus.dispatch("switchannotationeditormode", { source: window, mode });
      const set = (type, value) => app.eventBus.dispatch("switchannotationeditorparams", { source: window, type, value });
      if (kind === "pen") {
        if (c) set(P.INK_COLOR, hex);
        if (w) set(P.INK_THICKNESS, Math.max(1, Math.round(w)));
        // the Draw options show what the tool set
        const ci = document.getElementById("editorInkColor"), ti = document.getElementById("editorInkThickness");
        if (ci && c) ci.value = hex;
        if (ti && w) ti.value = String(Math.max(1, Math.round(w)));
      } else {
        if (c) set(P.HIGHLIGHT_DEFAULT_COLOR, hex);
        if (w) set(P.HIGHLIGHT_THICKNESS, Math.max(8, Math.min(24, Math.round(w))));
      }
      chestTool = chest;
      return true;
    }
    setTool(kind, false, chest);
    return true;
  };
  // PDF.js's editor modes and options (pdf.js 4.10)
  const PDFJS_MODE = { pen: 15, highlight: 9 };
  const PARAMS = { INK_COLOR: 21, INK_THICKNESS: 22, HIGHLIGHT_DEFAULT_COLOR: 32, HIGHLIGHT_THICKNESS: 33 };
  QSEdit.chestTool = () => chestTool;
  QSEdit.undo = () => step(true);
  QSEdit.redo = () => step(false);
  QSEdit.canUndo = () => hist.undo.some((x) => x.k !== "p" || hist.pdfjsCan) || snap() !== hist.last;
  QSEdit.canRedo = () => hist.redo.some((x) => x.k !== "p" || hist.pdfjsRedo);
  QSEdit.history = () => ({ undo: hist.undo.map((x) => x.k), redo: hist.redo.map((x) => x.k) });
  function clearHist() {
    hist.undo.length = 0;
    hist.redo.length = 0;
    hist.last = snap();
    showHist();
  }
  // PDF.js's tools: each undoable step of theirs is noted in the list
  function watchPdfjs() {
    app.eventBus._on("annotationeditoruimanager", ({ uiManager }) => {
      hist.ui = uiManager;
      hist.pdfjsCan = hist.pdfjsRedo = false;
      const add = uiManager.addCommands.bind(uiManager);
      uiManager.addCommands = (params) => {
        add(params);
        if (hist.busy || !params) return;
        const top = hist.undo[hist.undo.length - 1];
        // PDF.js keeps one step for a run of the same change (a colour
        // dragged through many values): one step here too
        if (params.overwriteIfSameType && top && top.k === "p" && top.type === params.type) return;
        // a drawing is one step: PDF.js keeps one for each stroke and one
        // more when the drawing is finished (type 41 is a stroke)
        if (top && top.k === "p" && top.type === 41 && !top.done &&
            (params.type === 41 || params.type === undefined)) {
          top.n = (top.n || 1) + 1;
          if (params.type === undefined) top.done = true;
          hist.redo.length = 0;
          return;
        }
        note({ k: "p", type: params.type });
      };
    });
    app.eventBus._on("annotationeditorstateschanged", (e) => {
      const d = (e && e.details) || {};
      if ("hasSomethingToUndo" in d) hist.pdfjsCan = !!d.hasSomethingToUndo;
      if ("hasSomethingToRedo" in d) hist.pdfjsRedo = !!d.hasSomethingToRedo;
      showHist();
    });
  }

  // ---- saving ------------------------------------------------------------
  // the error for a locked PDF: nothing is saved, and the screen says why
  function lockedError(what) {
    const e = new Error("this PDF is locked (encrypted by its owner), so your " + what +
      " can't be written into it. Nothing was saved. Undo the " + what +
      " to save it as it is, or ask for an unlocked copy.");
    e.locked = true;
    return e;
  }
  QSEdit.lockedError = lockedError;

  // A PDF its owner locked against changes (it opens without a password):
  // the edits go into a new, unlocked marked-up copy, and the file that
  // was opened stays as it is. The page asks first, once for each
  // document. Unlocking is the desktop's own code (unlock_marked_copy in
  // app/webapi_protect.py), run here; a build without it still refuses.
  const unlockSaid = new Set();
  function askUnlock(what) {
    return new Promise((res) => {
      const w = document.createElement("div");
      w.id = "qsUnlockAsk";
      w.setAttribute("role", "dialog");
      w.setAttribute("aria-modal", "true");
      w.style.cssText = "position:fixed;inset:0;z-index:100000;background:rgba(0,0,0,.45);display:flex;" +
        "align-items:center;justify-content:center;padding:16px;font:15px/1.45 system-ui,sans-serif";
      const b = document.createElement("div");
      b.style.cssText = "background:#fff;color:#111;max-width:440px;border-radius:10px;padding:18px 18px 14px;" +
        "box-shadow:0 8px 30px rgba(0,0,0,.35)";
      const h = document.createElement("div");
      h.style.cssText = "font-weight:600;margin-bottom:8px";
      h.textContent = "This PDF is locked by its owner";
      const t = document.createElement("div");
      t.textContent = "Its owner set it so it can't be changed. Your " + what + " can be saved in a new, " +
        "unlocked copy instead. The file you opened stays exactly as it is. Only do this if you're " +
        "allowed to mark up this document.";
      const row = document.createElement("div");
      row.style.cssText = "display:flex;gap:10px;justify-content:flex-end;margin-top:14px;flex-wrap:wrap";
      const mk = (label, id, primary) => {
        const x = document.createElement("button");
        x.type = "button";
        x.dataset.a = id;
        x.textContent = label;
        x.style.cssText = "font:inherit;padding:9px 14px;border-radius:8px;border:1px solid #888;min-height:44px;" +
          (primary ? "background:#1a5fb4;color:#fff;border-color:#1a5fb4" : "background:#fff;color:#111");
        return x;
      };
      const no = mk("Cancel", "no", false), yes = mk("Save a marked-up copy", "yes", true);
      const done = (v) => { w.remove(); res(v); };
      no.onclick = () => done(false);
      yes.onclick = () => done(true);
      row.append(no, yes);
      b.append(h, t, row);
      w.append(b);
      document.body.append(w);
      yes.focus();
    });
  }
  async function unlocked(bytes, what) {
    if (!window.QSPy || !window.QSPy.call) throw lockedError(what);
    const key = (app && app.pdfDocument && (app.pdfDocument.fingerprints || [])[0]) || "doc";
    if (!unlockSaid.has(key)) {
      if (!(await askUnlock(what))) {
        const e = new Error("this PDF is locked by its owner, and you chose not to save an unlocked copy. " +
          "Nothing was saved.");
        e.locked = true;
        e.cancelled = true;
        throw e;
      }
      unlockSaid.add(key);
    }
    const IN = "/tmp/qs_locked_in.pdf", OUT = "/tmp/qs_locked_out.pdf";
    try {
      await window.QSPy.ready();
      await window.QSPy.call("unlock_marked_copy", { path: IN, out: OUT }, { [IN]: new Uint8Array(bytes) });
      const out = await window.QSPy.readFile(OUT);
      return new Uint8Array(out);
    } catch (err) {
      const e = new Error("this PDF is locked by its owner and an unlocked copy couldn't be made (" +
        (err && err.message) + "). Nothing was saved.");
      e.locked = true;
      throw e;
    }
  }
  QSEdit.unlocked = unlocked;
  // the PDF as it stands, with PDF.js's notes and drawings and these edits
  async function bake() {
    closeEditor(true);
    const base = await app.pdfDocument.saveDocument();
    if (!hasEdits()) return { bytes: base, report: { removed: 0, covered: 0 } };
    let doc = await PDFLib.PDFDocument.load(base, { ignoreEncryption: true, updateMetadata: false });
    // a locked (encrypted) PDF: what this editor writes into it can't be
    // read back - the edit was lost while "Saved" was shown (Dec 8, on
    // a 389-page project manual locked by its owner). The edits go into
    // an unlocked marked-up copy once the user says yes (unlocked()).
    let copy = false;
    if (doc.isEncrypted) {
      doc = await PDFLib.PDFDocument.load(await unlocked(base, "edits"), { updateMetadata: false });
      if (doc.isEncrypted) throw lockedError("edits");
      copy = true;
    }
    // Dec 16 (a buyer's test: Edit text left the old words in the file
    // under a white box): the old words this editor can't take out of the
    // page itself (an unusual font or text command) go through the PDF
    // engine first - text only, line art and pictures stay
    const edits = realEdits();
    const stripped = await stripUncleared(doc, edits);
    if (stripped) {
      doc = await PDFLib.PDFDocument.load(stripped.bytes, { updateMetadata: false });
    }
    const got = await writeEdits(doc, edits, stripped ? stripped.done : null);
    if (stripped) got.report.engineRemoved = stripped.done.size;
    if (copy) got.report.unlocked = true;
    // no object streams: pdf-lib writes some big spec books' object streams
    // so that the desktop and the Python tools see no pages (web-jobs.js)
    let bytes = await doc.save({ useObjectStreams: false });
    if (got.redactPages.length) {
      // the desktop's redaction, run here (web-redact.js): only what is
      // under the boxes goes, then two readers prove it; any doubt throws
      // and nothing is saved. A build without the PDF engine still saves
      // the redacted pages as pictures.
      if (!window.QSRedact) throw new Error("the redaction part of this page didn't load. Nothing was saved.");
      const red = await window.QSRedact.apply(bytes, realEdits().shapes, { fallback: flatten });
      bytes = red.bytes;
      got.report.redact = red.report;
    }
    return { bytes, report: got.report };
  }

  // A build without the PDF engine: redacted pages are saved as pictures,
  // so what was under a box is not in the file any more (the page's text
  // goes with it)
  async function flatten(bytes, pagesList) {
    const lib = window.pdfjsLib;
    const pdf = await lib.getDocument({ data: bytes.slice(0), isEvalSupported: false }).promise;
    const doc = await PDFLib.PDFDocument.load(bytes, { ignoreEncryption: true });
    for (const pi of pagesList) {
      const page = await pdf.getPage(pi + 1);
      const vp = page.getViewport({ scale: 2.5, rotation: 0 });
      const c = document.createElement("canvas");
      c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height);
      await page.render({ canvasContext: c.getContext("2d"), viewport: vp, intent: "print",
                          annotationMode: lib.AnnotationMode.ENABLE_STORAGE }).promise;
      const png = await new Promise((res) => c.toBlob((b) => b.arrayBuffer().then(res), "image/png"));
      const img = await doc.embedPng(png);
      const old = doc.getPage(pi);
      const [x0, y0, x1, y1] = page.view;
      const rot = old.getRotation().angle;
      const fresh = doc.insertPage(pi, [x1 - x0, y1 - y0]);
      fresh.setMediaBox(x0, y0, x1 - x0, y1 - y0);
      fresh.drawImage(img, { x: x0, y: y0, width: x1 - x0, height: y1 - y0 });
      if (rot) fresh.setRotation(PDFLib.degrees(rot));
      doc.removePage(pi + 1);
    }
    await pdf.destroy();
    return doc.save({ useObjectStreams: false });
  }

  QSEdit.save = async function (name) {
    const { bytes, report } = await bake();
    const blob = new Blob([bytes], { type: "application/pdf" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    // a locked PDF's edits: a copy under its own name, so it isn't taken
    // for the file its owner issued
    a.download = report && report.unlocked ? String(name || "edited.pdf").replace(/\.pdf$/i, "") + " (marked up).pdf"
      : name || "edited.pdf";
    if (report && report.unlocked) report.savedAs = a.download;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
    return report;
  };
  QSEdit.reloadBytes = (bytes, what) => reload(bytes, what);
  QSEdit.has = () => hasEdits() || (app && app.pdfDocument && app.pdfDocument.annotationStorage.size > 0);
  QSEdit.edits = edits;
  QSEdit.setTool = (t, keepSel) => setTool(t, keepSel);
  QSEdit.tool = () => tool;
  QSEdit.picked = () => sel;
  QSEdit.deleteSel = () => deleteSel();
  QSEdit.bake = bake;
  // Search & Redact's matches ([{page, rect: [x0, y0, x1, y1] PDF space}])
  // as Redact boxes in the edit bar's colour; returns how many
  QSEdit.addRedactions = (hits) => {
    const color = currentColor();
    let n = 0;
    for (const h of hits || []) {
      const [x0, y0, x1, y1] = h.rect || [];
      if (![x0, y0, x1, y1].every(Number.isFinite)) continue;
      edits.shapes.push({ id: nextId++, page: h.page, kind: "redact", x1: x0, y1: y0, x2: x1, y2: y1,
                          color, width: 1.5 });
      n++;
    }
    drawAll();
    changed();
    return n;
  };

  // reload the PDF from new bytes, keeping its name and its takeoff
  // what: the step's name for Undo ("the page changes"); quiet: no step
  // is noted (Undo and Redo themselves); takeoff: the takeoff as it was
  // before the caller moved it to the new pages
  async function reload(bytes, what, quiet, takeoff) {
    let before = null;
    if (!quiet && !hist.busy && app.pdfDocument) {
      try { before = await docState(what); } catch (e) { console.error("undo copy:", e); }
    }
    if (before) {
      if (takeoff) before.takeoff = takeoff;
      note(before);
      // PDF.js starts over with the PDF: its own steps can't be reached
      dropPdfjs();
    } else if (!quiet && !hist.busy) {
      clearHist();
    }
    QSEdit.reloading = true;
    edits.texts = [];
    edits.shapes = [];
    sel = null;
    textCache.clear();
    const keepPage = app.page;
    try {
      await app.open({ data: bytes });
      await new Promise((res) => {
        const done = () => { app.eventBus.off("pagesloaded", done); res(); };
        app.eventBus.on("pagesloaded", done);
        setTimeout(res, 8000);
      });
    } finally {
      QSEdit.reloading = false;
    }
    hist.last = snap();
    showHist();
    return keepPage;
  }

  // ---- pages -------------------------------------------------------------
  async function openPages() {
    if (!app.pdfDocument) return say("Open a PDF first.");
    closeEditor(true);
    const n = app.pdfDocument.numPages;
    let plan = [];
    for (let i = 0; i < n; i++) plan.push({ from: i, rotate: 0 });
    let extra = null, extraCount = 0, picked = 0;
    const thumbs = {};
    const wrap = document.createElement("div");
    wrap.id = "qsPages";
    wrap.innerHTML = "<div class='box'><div style='padding:12px 12px 0;font-weight:700;font-size:16px'>" +
      "Pages</div><div style='padding:2px 12px;color:#4d5f5c;font-size:13px'>Pick a page, then " +
      "rotate, move, delete or insert after it. Drag a page to move it (on a touch screen, hold it " +
      "for a moment first). Nothing changes until Apply. Tick pages to extract them as a new PDF.</div>" +
      "<div class='grid'></div><div class='bar'>" +
      "<label for='qsPagesTo'>Move picked page to</label>" +
      "<input id='qsPagesTo' class='to' type='number' min='1' inputmode='numeric' aria-label='Move the picked page to this place'>" +
      "<button data-a='moveto'>Move</button>" +
      "<button data-a='blank'>Insert blank page</button>" +
      "<button data-a='file'>Insert pages from a PDF…</button>" +
      "<span style='flex:1'></span><button data-a='cancel'>Cancel</button>" +
      "<button data-a='apply' class='go'>Apply</button></div></div>";
    document.body.appendChild(wrap);
    const grid = wrap.querySelector(".grid");
    const fileIn = document.createElement("input");
    fileIn.type = "file"; fileIn.accept = "application/pdf,.pdf"; fileIn.style.display = "none";
    wrap.appendChild(fileIn);

    async function thumb(i) {
      if (thumbs[i]) return thumbs[i];
      const page = await app.pdfDocument.getPage(i + 1);
      const vp0 = page.getViewport({ scale: 1, rotation: 0 });
      const vp = page.getViewport({ scale: 150 / Math.max(vp0.width, vp0.height), rotation: 0 });
      const c = document.createElement("canvas");
      c.width = Math.ceil(vp.width); c.height = Math.ceil(vp.height);
      await page.render({ canvasContext: c.getContext("2d"), viewport: vp }).promise;
      thumbs[i] = { c, rot: page.rotate, w: vp0.width, h: vp0.height };
      return thumbs[i];
    }

    async function fill() {
      grid.innerHTML = "";
      for (let k = 0; k < plan.length; k++) {
        const p = plan[k];
        const box = document.createElement("div");
        box.className = "pg" + (k === picked ? " sel" : "");
        box.dataset.k = k;
        // a tick to take this page with Extract (web-protect.js reads plan[].sel)
        if (p.sel) box.classList.add("ticked");
        const tick = document.createElement("label");
        tick.className = "tick";
        tick.title = "Tick to extract this page";
        const ck = document.createElement("input");
        ck.type = "checkbox"; ck.checked = !!p.sel;
        ck.setAttribute("aria-label", "Extract page " + (k + 1));
        ck.addEventListener("change", () => {
          p.sel = ck.checked;
          box.classList.toggle("ticked", ck.checked);
          wrap.dispatchEvent(new CustomEvent("qspagesticked"));
        });
        tick.addEventListener("click", (e) => e.stopPropagation());       // not a pick
        tick.addEventListener("pointerdown", (e) => e.stopPropagation()); // not a drag
        tick.appendChild(ck);
        box.appendChild(tick);
        const holder = document.createElement("div");
        holder.style.cssText = "height:152px;display:flex;align-items:center;justify-content:center";
        let label;
        if (p.from !== undefined) {
          const t = await thumb(p.from);
          const c = document.createElement("canvas");
          c.width = t.c.width; c.height = t.c.height;
          c.getContext("2d").drawImage(t.c, 0, 0);
          c.style.transform = "rotate(" + ((t.rot + p.rotate) % 360) + "deg)";
          holder.appendChild(c);
          label = "Page " + (p.from + 1);
        } else {
          const blank = document.createElement("div");
          blank.style.cssText = "width:90px;height:116px;background:#fff;box-shadow:0 0 2px #888;" +
            "display:flex;align-items:center;justify-content:center;color:#889;font-size:12px";
          blank.textContent = p.blank ? "blank" : "inserted " + (p.insert + 1);
          if (p.rotate) blank.style.transform = "rotate(" + p.rotate + "deg)";
          holder.appendChild(blank);
          label = p.blank ? "New page" : "Inserted page";
        }
        box.appendChild(holder);
        const cap = document.createElement("div");
        cap.style.cssText = "font-size:12px;margin:2px 0";
        cap.textContent = (k + 1) + " - " + label;
        box.appendChild(cap);
        const btns = [["◀", "Move left", () => moveTo(k, k - 1)],
                      ["↺", "Rotate left", () => { p.rotate = (p.rotate + 270) % 360; fill(); }],
                      ["↻", "Rotate right", () => { p.rotate = (p.rotate + 90) % 360; fill(); }],
                      ["✕", "Delete page", () => {
                        if (plan.length === 1) return;
                        plan.splice(k, 1); picked = Math.min(picked, plan.length - 1); fill(); }],
                      ["▶", "Move right", () => moveTo(k, k + 1)]];
        for (const [t, tip, fn] of btns) {
          const b = document.createElement("button");
          b.type = "button"; b.textContent = t; b.title = tip;
          b.dataset.op = tip;
          b.addEventListener("click", (e) => { e.stopPropagation(); fn(); });
          box.appendChild(b);
        }
        box.addEventListener("click", () => {
          if (Date.now() - dragEnded < 400) return;      // the end of a drag isn't a pick
          picked = k; fill();
        });
        box.addEventListener("pointerdown", (e) => dragDown(e, k, box));
        box.addEventListener("contextmenu", (e) => { if (e.pointerType === "touch" || drag) e.preventDefault(); });
        grid.appendChild(box);
      }
      const to = wrap.querySelector("#qsPagesTo");
      if (to) { to.max = plan.length; to.placeholder = "1-" + plan.length; }
      wrap.dispatchEvent(new CustomEvent("qspagesticked"));
    }

    // Dragging a page to a new place, with a mouse, a finger or a pen (the
    // browser's own drag-and-drop doesn't start from a touch on an iPad).
    // A mouse drags once it has moved a little; a finger drags after it has
    // rested on the page for a moment, so a plain swipe still scrolls.
    const HOLD_MS = 320, SLOP = 8;
    let drag = null, dragEnded = 0;
    function dragDown(e, k, box) {
      if (e.button > 0 || e.target.closest("button") || drag) return;
      const touch = e.pointerType !== "mouse";
      drag = { k, box, id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY,
               on: false, touch, timer: 0, ghost: null, dest: null };
      if (touch) drag.timer = setTimeout(() => { if (drag && !drag.on) dragStart(); }, HOLD_MS);
      window.addEventListener("pointermove", dragMove, true);
      window.addEventListener("pointerup", dragUp, true);
      window.addEventListener("pointercancel", dragCancel, true);
    }
    function dragStart() {
      drag.on = true;
      wrap.classList.add("dragging");
      drag.box.classList.add("lift");
      const g = document.createElement("div");
      g.id = "qsPagesGhost";
      const c0 = drag.box.querySelector("canvas");
      if (c0) {
        const c = document.createElement("canvas");
        c.width = c0.width; c.height = c0.height;
        c.getContext("2d").drawImage(c0, 0, 0);
        c.style.transform = c0.style.transform;
        g.appendChild(c);
      }
      const t = document.createElement("div");
      t.textContent = "Page " + (drag.k + 1);
      g.appendChild(t);
      document.body.appendChild(g);
      drag.ghost = g;
      if (navigator.vibrate && drag.touch) { try { navigator.vibrate(10); } catch (e) { /* not allowed */ } }
      dragShow();
    }
    function dragShow() {
      const d = drag;
      d.ghost.style.left = d.x + "px";
      d.ghost.style.top = d.y + "px";
      for (const b of grid.querySelectorAll(".dropL,.dropR")) b.classList.remove("dropL", "dropR");
      d.dest = null;
      const el = document.elementFromPoint(d.x, d.y);
      let over = el && el.closest ? el.closest("#qsPages .pg") : null;
      if (!over) {                         // between pages or past the end: the nearest one
        let best = 1e9;
        for (const b of grid.querySelectorAll(".pg")) {
          const r = b.getBoundingClientRect();
          const dx = Math.max(r.left - d.x, 0, d.x - r.right), dy = Math.max(r.top - d.y, 0, d.y - r.bottom);
          const far = dx + dy * 3;         // the row counts for more than the column
          if (far < best) { best = far; over = b; }
        }
      }
      if (!over) return;
      const r = over.getBoundingClientRect();
      const after = d.x > r.left + r.width / 2;
      const k = parseInt(over.dataset.k, 10);
      const pos = k + (after ? 1 : 0);                 // before this place in today's order
      const dest = pos > d.k ? pos - 1 : pos;
      if (dest === d.k) return;                        // where it is already
      over.classList.add(after ? "dropR" : "dropL");
      d.dest = dest;
      // near the top or bottom of the list: scroll it
      const gr = grid.getBoundingClientRect();
      if (d.y < gr.top + 40) grid.scrollTop -= 14;
      else if (d.y > gr.bottom - 40) grid.scrollTop += 14;
    }
    function dragMove(e) {
      if (!drag || e.pointerId !== drag.id) return;
      drag.x = e.clientX; drag.y = e.clientY;
      const far = Math.hypot(drag.x - drag.x0, drag.y - drag.y0) > SLOP;
      if (!drag.on) {
        if (drag.touch) { if (far) dragCancel(e); return; }   // a swipe: let it scroll
        if (!far) return;
        dragStart();
      }
      e.preventDefault();
      dragShow();
    }
    function dragDone() {
      const d = drag;
      drag = null;
      clearTimeout(d.timer);
      window.removeEventListener("pointermove", dragMove, true);
      window.removeEventListener("pointerup", dragUp, true);
      window.removeEventListener("pointercancel", dragCancel, true);
      if (d.ghost) d.ghost.remove();
      wrap.classList.remove("dragging");
      d.box.classList.remove("lift");
      for (const b of grid.querySelectorAll(".dropL,.dropR")) b.classList.remove("dropL", "dropR");
      return d;
    }
    function dragUp(e) {
      if (!drag || e.pointerId !== drag.id) return;
      const d = dragDone();
      if (!d.on) return;                               // a click or a tap: picks the page
      dragEnded = Date.now();
      if (d.dest !== null) moveTo(d.k, d.dest);
    }
    function dragCancel(e) {
      if (!drag || (e && e.pointerId !== undefined && e.pointerId !== drag.id)) return;
      // a finger already carrying a page: some browsers end the pointer here
      // and go on with touch events - those finish the drag (below)
      if (e && e.type === "pointercancel" && drag.on && drag.touch) return;
      const d = dragDone();
      if (d.on) dragEnded = Date.now();
    }
    // while a page is held, the list mustn't scroll under the finger (this
    // has to be said before the browser starts the scroll); the finger's
    // own events also carry the drag, for browsers that stop the pointer
    wrap.addEventListener("touchmove", (e) => {
      if (!drag || !drag.on) return;
      e.preventDefault();
      const t = e.touches[0];
      if (t) { drag.x = t.clientX; drag.y = t.clientY; dragShow(); }
    }, { passive: false });
    wrap.addEventListener("touchend", () => {
      if (!drag || !drag.touch) return;
      const d = dragDone();
      if (!d.on) return;
      dragEnded = Date.now();
      if (d.dest !== null) moveTo(d.k, d.dest);
    });
    wrap.addEventListener("touchcancel", () => {
      if (!drag || !drag.touch) return;
      const d = dragDone();
      if (d.on) dragEnded = Date.now();
    });

    function moveTo(from, to) {
      if (to < 0 || to >= plan.length || from === to) return;
      const [p] = plan.splice(from, 1);
      plan.splice(to, 0, p);
      picked = to;
      fill();
    }

    // "Move picked page to [n]": for long files, and where dragging is awkward
    function moveToTyped() {
      const to = wrap.querySelector("#qsPagesTo");
      const n = parseInt(to.value, 10);
      if (!(n >= 1 && n <= plan.length)) { say("Type a place from 1 to " + plan.length + "."); to.focus(); return; }
      to.value = "";
      moveTo(picked, n - 1);
    }
    wrap.querySelector("[data-a=moveto]").addEventListener("click", moveToTyped);
    wrap.querySelector("#qsPagesTo").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); moveToTyped(); } });
    wrap.querySelector("[data-a=blank]").addEventListener("click", async () => {
      const ref = plan[picked];
      let size = [612, 792];
      if (ref && ref.from !== undefined) {
        const t = await thumb(ref.from);
        size = [t.w, t.h];
      }
      plan.splice(picked + 1, 0, { blank: true, size, rotate: 0 });
      picked++;
      fill();
    });
    wrap.querySelector("[data-a=file]").addEventListener("click", () => fileIn.click());
    fileIn.addEventListener("change", async () => {
      const f = fileIn.files && fileIn.files[0];
      if (!f) return;
      if (extra) return say("One PDF can be inserted at a time; Apply first.");
      try {
        extra = new Uint8Array(await f.arrayBuffer());
        const d = await PDFLib.PDFDocument.load(extra, { ignoreEncryption: true });
        extraCount = d.getPageCount();
      } catch (e) {
        extra = null;
        return say("That file couldn't be read as a PDF.");
      }
      const add = [];
      for (let i = 0; i < extraCount; i++) add.push({ insert: i, rotate: 0 });
      plan.splice(picked + 1, 0, ...add);
      picked += extraCount;
      fill();
    });
    wrap.querySelector("[data-a=cancel]").addEventListener("click", () => { if (drag) dragCancel(); wrap.remove(); });
    wrap.querySelector("[data-a=apply]").addEventListener("click", async () => {
      const go = wrap.querySelector("[data-a=apply]");
      go.disabled = true;
      go.textContent = "Working…";
      try {
        const { bytes } = await bake();
        const out = await applyPages(bytes, plan, extra);
        const order = plan.map((p) => (p.from !== undefined ? p.from : null));
        const tk = takeoffNow();
        if (window.QSTakeoff && typeof window.QSTakeoff.remapPages === "function") {
          window.QSTakeoff.remapPages(order);
        }
        wrap.remove();
        await reload(out, "the page changes", false, tk);
        say("Pages changed. Save PDF keeps them. Undo puts them back.");
      } catch (e) {
        console.error("pages:", e);
        go.disabled = false;
        go.textContent = "Apply";
        say("The pages couldn't be changed: " + (e && e.message));
      }
    });
    QSEdit.pagesPlan = () => plan;
    QSEdit.pagesPicked = () => plan[picked];
    await fill();
    return wrap;
  }
  QSEdit.openPages = openPages;

  // ---- one page moved: a thumbnail dragged in the side panel ------------
  // (Roger, Dec 7, on his iPad: drag a thumbnail to reorder.)
  // The same as Pages' Apply with that one move: the edits are baked in,
  // the takeoff follows its pages, and Save PDF writes the new order.
  let moving = false;
  async function movePage(from, to) {
    if (!app.pdfDocument || moving) return false;
    const n = app.pdfDocument.numPages;
    if (from === to || from < 0 || to < 0 || from >= n || to >= n) return false;
    moving = true;
    closeEditor(true);
    try {
      const plan = [];
      for (let i = 0; i < n; i++) plan.push({ from: i, rotate: 0 });
      const [p] = plan.splice(from, 1);
      plan.splice(to, 0, p);
      const { bytes } = await bake();
      const out = await applyPages(bytes, plan, null);
      const tk = takeoffNow();
      if (window.QSTakeoff && typeof window.QSTakeoff.remapPages === "function") {
        window.QSTakeoff.remapPages(plan.map((q) => q.from));
      }
      await reload(out, "the moved page", false, tk);
      app.page = to + 1;
      say("Page " + (from + 1) + " moved to " + (to + 1) + ". Save PDF keeps the new order.");
      if (window.QSWeb) window.QSWeb.tell("Page " + (from + 1) + " moved to " + (to + 1) + ".");
      return true;
    } catch (e) {
      console.error("move page:", e);
      say("The page couldn't be moved: " + (e && e.message));
      return false;
    } finally {
      moving = false;
    }
  }
  QSEdit.movePage = movePage;

  // A mouse drags a thumbnail once it has moved a little; a finger after it
  // has rested on it for a moment (a plain swipe still scrolls the list).
  // The browser's own drag-and-drop doesn't start from a touch on an iPad,
  // and a long press on a link there opens Safari's preview, so both are
  // turned off on the thumbnails.
  function thumbDrag() {
    const view = document.getElementById("thumbnailView");
    const host = document.getElementById("sidebarContent") || view;
    if (!view) return;
    // the box that really scrolls the page list (PDF.js has changed which
    // one it is between versions): the first one, from the list outwards,
    // that is taller inside than out and allowed to scroll
    const listBox = () => {
      for (let el = view; el && el !== document.body; el = el.parentElement) {
        if (el.scrollHeight > el.clientHeight + 1 && /auto|scroll/.test(getComputedStyle(el).overflowY)) return el;
      }
      return view;
    };
    const css = document.createElement("style");
    css.textContent = "#thumbnailView a,#thumbnailView .thumbnail,#thumbnailView img{-webkit-touch-callout:none;" +
      "-webkit-user-select:none;user-select:none;-webkit-user-drag:none}" +
      "#qsThumbGhost{position:fixed;z-index:200001;pointer-events:none;opacity:.85;transform:translate(-50%,-50%) scale(1.05);" +
      "box-shadow:0 6px 18px rgba(0,0,0,.3);background:#fff;border-radius:4px}" +
      "#qsThumbGhost img,#qsThumbGhost canvas{display:block;max-width:110px;max-height:140px}" +
      "#thumbnailView .thumbnail.qsLift{opacity:.35}" +
      "#thumbnailView .thumbnail.qsDropB{box-shadow:0 -4px 0 #0e6a60}" +
      "#thumbnailView .thumbnail.qsDropA{box-shadow:0 4px 0 #0e6a60}";
    document.head.appendChild(css);
    const HOLD_MS = 320, SLOP = 8;
    let d = null, ended = 0;
    const thumbOf = (el) => el && el.closest ? el.closest("#thumbnailView .thumbnail[data-page-number]") : null;
    const clear = () => { for (const t of view.querySelectorAll(".qsDropA,.qsDropB")) t.classList.remove("qsDropA", "qsDropB"); };
    function down(e) {
      const t = thumbOf(e.target);
      if (!t || d || e.button > 0 || !app.pdfDocument || app.pdfDocument.numPages < 2) return;
      d = { t, k: parseInt(t.dataset.pageNumber, 10) - 1, id: e.pointerId, x0: e.clientX, y0: e.clientY,
            x: e.clientX, y: e.clientY, on: false, touch: e.pointerType !== "mouse", timer: 0, raf: 0, sc: null, ghost: null, dest: null };
      if (d.touch) d.timer = setTimeout(() => { if (d && !d.on) lift(); }, HOLD_MS);
      window.addEventListener("pointermove", move, true);
      window.addEventListener("pointerup", up, true);
      window.addEventListener("pointercancel", cancel, true);
    }
    function lift() {
      d.on = true;
      d.t.classList.add("qsLift");
      const g = document.createElement("div");
      g.id = "qsThumbGhost";
      const src = d.t.querySelector("img, canvas");
      if (src && src.tagName === "IMG") g.appendChild(src.cloneNode());
      else if (src) {
        const c = document.createElement("canvas");
        c.width = src.width; c.height = src.height;
        c.getContext("2d").drawImage(src, 0, 0);
        g.appendChild(c);
      }
      document.body.appendChild(g);
      d.ghost = g;
      d.sc = listBox();
      show();
      d.raf = requestAnimationFrame(edge);
    }
    // held near the top or bottom of the list, or past it: the list scrolls,
    // faster the nearer the edge, every frame, whether the finger moves or not
    function edge() {
      if (!d || !d.on) return;
      const sc = d.sc, r = sc.getBoundingClientRect();
      const zone = Math.min(64, r.height / 4);
      let v = 0;
      if (d.y < r.top + zone) v = -Math.min(1, (r.top + zone - d.y) / zone);
      else if (d.y > r.bottom - zone) v = Math.min(1, (d.y - (r.bottom - zone)) / zone);
      if (v) {
        const before = sc.scrollTop;
        sc.scrollTop += Math.round(v * (3 + 21 * Math.abs(v)));
        if (sc.scrollTop !== before) show();
      }
      d.raf = requestAnimationFrame(edge);
    }
    function show() {
      d.ghost.style.left = d.x + "px";
      d.ghost.style.top = d.y + "px";
      clear();
      d.dest = null;
      let over = null, best = 1e9;
      for (const t of view.querySelectorAll(".thumbnail[data-page-number]")) {
        const r = t.getBoundingClientRect();
        const far = Math.max(r.top - d.y, 0, d.y - r.bottom) * 3 + Math.max(r.left - d.x, 0, d.x - r.right);
        if (far < best) { best = far; over = t; }
      }
      if (!over) return;
      const r = over.getBoundingClientRect();
      const after = d.y > r.top + r.height / 2;
      const k = parseInt(over.dataset.pageNumber, 10) - 1;
      const pos = k + (after ? 1 : 0);
      const dest = pos > d.k ? pos - 1 : pos;
      if (dest === d.k) return;
      over.classList.add(after ? "qsDropA" : "qsDropB");
      d.dest = dest;
    }
    function move(e) {
      if (!d || e.pointerId !== d.id) return;
      d.x = e.clientX; d.y = e.clientY;
      const far = Math.hypot(d.x - d.x0, d.y - d.y0) > SLOP;
      if (!d.on) {
        if (d.touch) { if (far) cancel(e); return; }
        if (!far) return;
        lift();
      }
      e.preventDefault();
      show();
    }
    function done() {
      const x = d;
      d = null;
      clearTimeout(x.timer);
      cancelAnimationFrame(x.raf);
      window.removeEventListener("pointermove", move, true);
      window.removeEventListener("pointerup", up, true);
      window.removeEventListener("pointercancel", cancel, true);
      if (x.ghost) x.ghost.remove();
      x.t.classList.remove("qsLift");
      clear();
      return x;
    }
    function drop(x) {
      ended = Date.now();
      if (x.dest !== null) movePage(x.k, x.dest);
    }
    function up(e) {
      if (!d || e.pointerId !== d.id) return;
      const x = done();
      if (x.on) drop(x);
    }
    function cancel(e) {
      if (!d || (e && e.pointerId !== undefined && e.pointerId !== d.id)) return;
      // a finger already carrying a page: Safari may end the pointer here
      // and go on with touch events, which finish the drag (below)
      if (e && e.type === "pointercancel" && d.on && d.touch) return;
      const x = done();
      if (x.on) ended = Date.now();
    }
    view.addEventListener("pointerdown", down);
    view.addEventListener("dragstart", (e) => { if (thumbOf(e.target)) e.preventDefault(); });
    view.addEventListener("contextmenu", (e) => { if (thumbOf(e.target) && (d || e.pointerType === "touch")) e.preventDefault(); });
    // the end of a drag is not a click on the thumbnail (no jump to it)
    view.addEventListener("click", (e) => {
      if (Date.now() - ended < 400 && thumbOf(e.target)) { e.preventDefault(); e.stopPropagation(); }
    }, true);
    // while a page is held the list must not scroll under the finger; the
    // finger's own events also carry the drag where the pointer stops
    host.addEventListener("touchstart", () => {}, { passive: true });
    host.addEventListener("touchmove", (e) => {
      if (!d || !d.on) return;
      e.preventDefault();
      const t = e.touches[0];
      if (t) { d.x = t.clientX; d.y = t.clientY; show(); }
    }, { passive: false });
    host.addEventListener("touchend", () => {
      if (!d || !d.touch) return;
      const x = done();
      if (x.on) drop(x);
    });
    host.addEventListener("touchcancel", () => {
      if (!d || !d.touch) return;
      const x = done();
      if (x.on) ended = Date.now();
    });
  }

  // PDF.js 4.10's Draw keeps the drawing open for more strokes; leaving
  // Draw (another tool, or Draw again) switched the mode before finishing
  // it, which threw and lost the drawing, and Save PDF before leaving
  // saved without it (found Dec 22). So the drawing is finished first.
  function finishDrawing() {
    const v = app && app.pdfViewer;
    if (!v) return;
    for (let i = 0; i < (v.pagesCount || 0); i++) {
      const pv = v.getPageView(i), l = pv && pv.annotationEditorLayer && pv.annotationEditorLayer.annotationEditorLayer;
      try { if (l && typeof l.commitOrRemove === "function") l.commitOrRemove(); } catch (e) { /* a page not drawn yet */ }
    }
  }
  function guardDrawing() {
    const v = app.pdfViewer;
    const d = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(v), "annotationEditorMode");
    if (d && d.set && d.get) {
      Object.defineProperty(v, "annotationEditorMode", { configurable: true,
        get() { return d.get.call(this); },
        set(x) { if (!x || x.mode !== d.get.call(this)) finishDrawing(); d.set.call(this, x); } });
    }
    // every Save (Save PDF, Save Job, the estimate's and the field's copies)
    // goes through saveDocument
    app.eventBus.on("documentloaded", () => {
      const proto = app.pdfDocument && Object.getPrototypeOf(app.pdfDocument);
      if (!proto || proto.__qsFinish || typeof proto.saveDocument !== "function") return;
      const save = proto.saveDocument;
      proto.saveDocument = function (...a) { finishDrawing(); return save.apply(this, a); };
      proto.__qsFinish = true;
    });
  }
  QSEdit.finishDrawing = () => finishDrawing();

  function start() {
    app = window.PDFViewerApplication;
    makeBar();
    thumbDrag();
    guardDrawing();
    app.eventBus.on("pagerendered", (e) => {
      draw(e.pageNumber - 1);
      if (tool === "text") words(e.pageNumber - 1).catch(() => null);
    });
    app.eventBus.on("annotationeditormodechanged", otherToolPicked);
    // Fill & Sign: a tap anywhere else lets go of the picked item
    document.addEventListener("pointerdown", (e) => {
      if (!isFs(tool) || !sel || !e.target.closest) return;
      if (e.target.closest(".qsFsItem,#qsTextBox,#qsSignBar,#qsSignPad")) return;
      sel = null;
      drawAll();
    }, true);
    app.eventBus.on("documentloaded", () => {
      textCache.clear();
      if (!QSEdit.reloading) { edits.texts = []; edits.shapes = []; sel = null; clearHist(); }
    });
    watchPdfjs();
    showHist();
  }

  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("edit:", e));
  });
})();
