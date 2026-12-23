// QuantiSheet on the web - Password & Split (Dec 8). The desktop's own
// Password Protect (AES-256, a password to open, a permissions password,
// allow printing / copying / editing), Remove Security, Split Document
// (every N pages, at each top-level bookmark, or by page ranges) and
// Extract, run here by the desktop's code (app/webapi_protect.py through
// web-py.js). Nothing is uploaded: the PDF and the passwords stay on this
// device.
//
// Every file is checked twice before it is offered: the desktop's code
// opens it again, and then PDF.js - a different PDF reader - opens it as
// someone receiving it would (the password is needed, it unlocks it, the
// limits are the ones picked; each split part has the pages it says, word
// for word). A file that fails is never downloaded.
//
// Someone else's protection isn't lifted: Remove Security, and changing a
// protected file's protection, need its permissions password, and a
// protected file is split only after Remove Security.
//
// Extract in the Pages window (Dec 9): tick pages there and Extract saves
// them as a new PDF, in the order and turned the way they are shown, with
// the same two checks. The PDF open here isn't changed.
(function () {
  "use strict";
  const IN = "/job/protect-in.pdf", OUT = "/job/protect-out.pdf";
  const PARTS = "/job/split-parts", ZIP = "/job/split-parts.zip";
  let box = null, app = null, tab = "password", info = null, infoFor = null, busy = false;
  let made = [];                        // the last split's files: {name, bytes, pages}
  let note = null;                      // where say() goes while the Pages window extracts

  const SVG = (d) => "<svg viewBox='0 0 24 24' width='24' height='24' aria-hidden='true' fill='none' " +
    "stroke='currentColor' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'>" + d + "</svg>";
  const ICON = SVG("<rect x='5' y='11' width='14' height='10' rx='2'/><path d='M8 11V7a4 4 0 0 1 8 0v4'/>");

  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function W() { return window.QSWeb || {}; }
  function baseName() { return ((W().name && W().name()) || "document.pdf").replace(/\.pdf$/i, ""); }

  function css() {
    const s = document.createElement("style");
    s.textContent =
      "#qsProtect{position:fixed;inset:0;z-index:200000;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsProtect .box{background:#fff;border-radius:8px;width:min(640px,96vw);max-height:94vh;display:flex;" +
      "flex-direction:column;font:15px system-ui,sans-serif;color:#1d2b29}" +
      "#qsProtect .tabs{display:flex;gap:4px;padding:10px 12px 0;border-bottom:1px solid #d5dedc}" +
      "#qsProtect .tabs button{border:1px solid #c9d3d1;border-bottom:0;border-radius:6px 6px 0 0;background:#f6f8f7;" +
      "padding:0 14px;min-height:44px;font:600 15px system-ui,sans-serif;color:#1d2b29;cursor:pointer}" +
      "#qsProtect .tabs button.on{background:#fff;color:#0e6a60;border-color:#0e6a60}" +
      "#qsProtect .tabs .x{margin-left:auto;border-radius:6px;border:1px solid #0e6a60;background:#0e6a60;color:#fff}" +
      "#qsProtect .body{overflow:auto;padding:10px 14px;-webkit-overflow-scrolling:touch}" +
      "#qsProtect .state{padding:8px 10px;border-left:3px solid #0e6a60;background:#f6f8f7;font-size:14px;margin:0 0 10px}" +
      "#qsProtect .state.locked{border-color:#b26a00;background:#fff7e6}" +
      "#qsProtect fieldset{border:1px solid #d5dedc;border-radius:6px;margin:0 0 10px;padding:6px 10px 10px}" +
      "#qsProtect legend{font-weight:700;padding:0 4px}" +
      "#qsProtect label.ck{display:flex;align-items:center;gap:10px;min-height:44px;cursor:pointer}" +
      "#qsProtect label.ck input[type=checkbox],#qsProtect label.ck input[type=radio]{width:22px;height:22px;margin:0;flex:none}" +
      "#qsProtect .f{display:flex;flex-direction:column;gap:2px;margin:4px 0}" +
      "#qsProtect .f span{font-size:13px;color:#4d5f5c}" +
      // 16 px text: an iPhone doesn't zoom the page when a field is tapped
      "#qsProtect input[type=password],#qsProtect input[type=text],#qsProtect input[type=number]{min-height:44px;" +
      "box-sizing:border-box;border:1px solid #9fb3af;border-radius:5px;padding:0 10px;font:16px system-ui,sans-serif;width:100%}" +
      "#qsProtect input[type=number]{width:90px}" +
      "#qsProtect .row{display:flex;flex-wrap:wrap;gap:8px;align-items:center}" +
      "#qsProtect .sub{margin:0 0 0 32px}" +
      "#qsProtect .hint{font-size:13px;color:#4d5f5c;margin:4px 0}" +
      "#qsProtect button.b{min-height:44px;padding:0 16px;border:1px solid #0e6a60;border-radius:5px;background:#fff;" +
      "color:#0e6a60;font:600 15px system-ui,sans-serif;cursor:pointer}" +
      "#qsProtect button.go{background:#0e6a60;color:#fff}#qsProtect button.b:disabled{opacity:.45;cursor:default}" +
      "#qsProtect .msg{padding:8px 14px;min-height:20px;font-size:14px;color:#33443f;border-top:1px solid #e3e9e7}" +
      "#qsProtect .msg.warn{color:#b3261e;font-weight:600}#qsProtect .msg.good{color:#0e6a60;font-weight:600}" +
      "#qsProtect.busy .msg::after{content:' Working…';color:#0e6a60;font-weight:600}" +
      "#qsProtect.busy .box{cursor:progress}" +
      "#qsProtect ul.parts{list-style:none;margin:6px 0;padding:0}" +
      "#qsProtect ul.parts li{display:flex;align-items:center;gap:8px;padding:4px 0;border-bottom:1px solid #eef2f1}" +
      "#qsProtect ul.parts li span{flex:1;word-break:break-word;font-size:14px}" +
      "#qsProtect .foot{padding:4px 14px 10px;font-size:12px;color:#5d6d69}" +
      // Extract in the Pages window: what it did, above the buttons
      "#qsPages .xmsg{padding:0 12px 8px;font:14px system-ui,sans-serif;color:#33443f}#qsPages .xmsg:empty{display:none}" +
      "#qsPages .xmsg.warn{color:#b3261e;font-weight:600}#qsPages .xmsg.good{color:#0e6a60;font-weight:600}" +
      "#qsPages .bar button:disabled{opacity:.45;cursor:default}" +
      "@media (max-width:699px){#qsProtect .box{width:100vw;height:100%;max-height:none;border-radius:0;" +
      "padding-bottom:env(safe-area-inset-bottom)}#qsProtect .tabs{padding-top:calc(10px + env(safe-area-inset-top))}}" +
      // the button beside Pages: an icon over its name on the iPad's rail
      // and the phone's bar, as the tools next to it
      "#qsEditProtect svg{display:none}html body.qsTablet #qsEditProtect svg,html body.qsPhone #qsEditProtect svg{display:block}";
    document.head.appendChild(s);
  }

  function say(t, kind) {
    const m = box && box.querySelector(".msg");
    if (!m) { if (note) note(t, kind); return; }
    m.textContent = t || "";
    m.classList.toggle("warn", kind === "warn");
    m.classList.toggle("good", kind === "good");
  }
  function setBusy(on) {
    busy = on;
    if (!box) return;
    box.classList.toggle("busy", on);
    for (const b of box.querySelectorAll("button.b")) b.disabled = on;
  }

  function download(bytes, name, type) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: type || "application/pdf" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  // ---- the PDF as it stands -------------------------------------------
  function edited() {
    return !!(window.QSEdit && window.QSEdit.has && window.QSEdit.has());
  }
  // The bytes the tools work on: the PDF with the edits written in, as
  // Save PDF writes it. A protected PDF: its own bytes (the editor can't
  // write into it - Save PDF says so too), so edits would be lost: stop.
  async function source() {
    if (!app.pdfDocument) throw new Error("Open a PDF first.");
    const own = await app.pdfDocument.getData();
    const st = await state(own);
    if (st.encrypted) {
      if (edited()) {
        throw new Error("This PDF is protected and has edits that can't be written into it. " +
                        "Undo the edits first; nothing was saved.");
      }
      return { bytes: own, st };
    }
    if (window.QSEdit && window.QSEdit.bake) return { bytes: (await window.QSEdit.bake()).bytes, st };
    return { bytes: await app.pdfDocument.saveDocument(), st };
  }

  async function engine() {
    try {
      return await window.QSPy.ready((t) => say(t));
    } catch (e) {
      throw new Error("Passwords and Split need the PDF engine, and it couldn't load: " + (e && e.message));
    }
  }
  async function call(name, args, files) {
    const py = await engine();
    try {
      return await window.QSPy.call(name, args, files);
    } finally {
      try { py.globals.set("_qs_args", ""); } catch (e) { /* passwords: not kept */ }
    }
  }

  // is this PDF protected, and how (asked once per opened PDF)
  async function state(bytes) {
    const key = app.pdfDocument && app.pdfDocument.fingerprints ? app.pdfDocument.fingerprints.join("/") : "";
    if (info && infoFor === key) return info;
    const got = await call("security_info", { path: IN }, { [IN]: bytes || await app.pdfDocument.getData() });
    info = got; infoFor = key;
    return info;
  }

  // ---- the independent check (PDF.js) --------------------------------
  const PF = () => (window.pdfjsLib && window.pdfjsLib.PermissionFlag) || { PRINT: 4, MODIFY_CONTENTS: 8, COPY: 16 };
  async function pdfjsOpen(bytes, password) {
    const opts = { data: bytes.slice(0), isEvalSupported: false, stopAtErrors: true };
    if (password !== undefined) opts.password = password;
    const task = window.pdfjsLib.getDocument(opts);
    try {
      return await task.promise;
    } catch (e) {
      try { await task.destroy(); } catch (x) { /* gone */ }
      throw e;
    }
  }
  async function words(pdf, n) {
    const tc = await (await pdf.getPage(n)).getTextContent();
    return tc.items.map((i) => i.str).join(" ").split(/\s+/).filter(Boolean).join(" ");
  }
  function isPw(e) { return e && (e.name === "PasswordException" || /password/i.test(e.message || "")); }

  async function checkProtected(bytes, want, srcBytes) {
    const bad = [];
    if (want.open) {
      try { const d = await pdfjsOpen(bytes); await d.destroy(); bad.push("it opens without a password"); }
      catch (e) { if (!isPw(e)) bad.push("it couldn't be read (" + (e && e.message) + ")"); }
      try { const d = await pdfjsOpen(bytes, want.open + "x-wrong"); await d.destroy(); bad.push("a wrong password opens it"); }
      catch (e) { if (!isPw(e)) bad.push("it couldn't be read (" + (e && e.message) + ")"); }
    }
    let d;
    try { d = await pdfjsOpen(bytes, want.open || undefined); }
    catch (e) { bad.push(want.open ? "the password doesn't open it" : "it doesn't open"); return bad; }
    try {
      if (d.numPages !== want.pages) bad.push("it has " + d.numPages + " pages, not " + want.pages);
      // the words of the first page read back (the decryption is right)
      const src = await pdfjsOpen(srcBytes);
      try {
        if (await words(d, 1) !== await words(src, 1)) bad.push("its first page doesn't read the same");
      } finally { await src.destroy(); }
      if (want.limits) {
        const p = await d.getPermissions();
        const f = PF();
        const has = (bit) => !p || p.includes(bit);
        for (const [k, bit, name] of [["print", f.PRINT, "printing"], ["copy", f.COPY, "copying"],
                                      ["edit", f.MODIFY_CONTENTS, "editing"]]) {
          if (has(bit) !== !!want[k]) bad.push(name + " is " + (has(bit) ? "allowed" : "not allowed"));
        }
      }
    } finally { await d.destroy(); }
    return bad;
  }

  async function checkPart(bytes, srcPdf, pages) {
    const d = await pdfjsOpen(bytes);
    try {
      if (d.numPages !== pages.length) return "it has " + d.numPages + " pages, not " + pages.length;
      for (let k = 0; k < pages.length; k++) {
        if (await words(d, k + 1) !== await words(srcPdf, pages[k])) return "its page " + (k + 1) + " isn't page " + pages[k];
      }
      return "";
    } finally { await d.destroy(); }
  }

  // ---- Password -------------------------------------------------------
  function allowedText(a) {
    const yes = [], no = [];
    for (const [k, n] of [["print", "printing"], ["copy", "copying"], ["edit", "editing"]]) (a && a[k] ? yes : no).push(n);
    return (yes.length ? yes.join(", ") + " allowed" : "") + (yes.length && no.length ? "; " : "") +
      (no.length ? no.join(", ") + " not allowed" : "");
  }

  function passwordTab(body) {
    const st = info || {};
    const prot = !!st.encrypted;
    body.innerHTML =
      "<div class='state" + (prot ? " locked" : "") + "'>" + (prot
        ? (st.needs_password ? "This PDF is protected: it needs a password to open."
          : "This PDF is protected (" + esc(st.method || "encrypted") + "): " + esc(allowedText(st.allowed)) + ".")
        : "This PDF isn't protected. Pick what to protect, then save a protected copy - this one stays as it is.") +
      "</div>" +
      (prot ? "<fieldset><legend>Remove Security</legend>" +
        "<div class='hint'>Saves a copy without a password. It needs this PDF's permissions password (the " +
        "owner's), so someone else's protection isn't lifted.</div>" +
        "<label class='f'><span>Permissions password of this PDF</span>" +
        "<input type='password' id='qsPrCur' autocomplete='off'></label>" +
        "<div class='row'><button class='b go' data-a='unprotect'>Save unlocked copy</button>" +
        "<button class='b' data-a='unprotect-open'>Unlock and keep working on it</button></div></fieldset>" : "") +
      "<fieldset><legend>" + (prot ? "Change the protection" : "Password Protect") + "</legend>" +
      (prot ? "<div class='hint'>Uses the permissions password above too.</div>" : "") +
      "<label class='ck'><input type='checkbox' id='qsPrOpenOn' checked> Require a password to open</label>" +
      "<div class='sub' id='qsPrOpenBox'><label class='f'><span>Password to open</span>" +
      "<input type='password' id='qsPrOpen' autocomplete='new-password'></label>" +
      "<label class='f'><span>Type it again</span><input type='password' id='qsPrOpen2' autocomplete='new-password'></label></div>" +
      "<label class='ck'><input type='checkbox' id='qsPrLimOn'> Limit printing, copying and editing</label>" +
      "<div class='sub' id='qsPrLimBox' hidden>" +
      "<label class='ck'><input type='checkbox' id='qsPrPrint' checked> Allow printing</label>" +
      "<label class='ck'><input type='checkbox' id='qsPrCopy' checked> Allow copying text and images</label>" +
      "<label class='ck'><input type='checkbox' id='qsPrEdit'> Allow editing and comments</label>" +
      "<label class='f'><span>Permissions password (needed to change these limits later; not the same as the open password)</span>" +
      "<input type='password' id='qsPrOwner' autocomplete='new-password'></label>" +
      "<label class='f'><span>Type it again</span><input type='password' id='qsPrOwner2' autocomplete='new-password'></label></div>" +
      "<div class='hint'>Saved as a new AES-256 encrypted copy. Keep the passwords safe: they can't be recovered.</div>" +
      "<div class='row'><button class='b go' data-a='protect'>Save protected copy</button></div></fieldset>";
    const $ = (id) => body.querySelector("#" + id);
    const sync = () => {
      $("qsPrOpenBox").hidden = !$("qsPrOpenOn").checked;
      $("qsPrLimBox").hidden = !$("qsPrLimOn").checked;
    };
    $("qsPrOpenOn").onchange = sync;
    $("qsPrLimOn").onchange = sync;
    body.querySelector("[data-a=protect]").onclick = () => run(protect);
    if (prot) {
      body.querySelector("[data-a=unprotect]").onclick = () => run(() => unprotect(false));
      body.querySelector("[data-a=unprotect-open]").onclick = () => run(() => unprotect(true));
    }
  }

  async function protect() {
    const $ = (id) => box.querySelector("#" + id);
    const openOn = $("qsPrOpenOn").checked, limOn = $("qsPrLimOn").checked;
    const open = openOn ? $("qsPrOpen").value : "";
    const owner = limOn ? $("qsPrOwner").value : "";
    if (!openOn && !limOn) return say("Pick a password to open, limits, or both.", "warn");
    if (openOn && !open) return say("Type the password to open.", "warn");
    if (openOn && open !== $("qsPrOpen2").value) return say("The two open passwords don't match.", "warn");
    if (limOn && !owner) return say("Type a permissions password, so the limits can't be lifted by anyone.", "warn");
    if (limOn && owner !== $("qsPrOwner2").value) return say("The two permissions passwords don't match.", "warn");
    if (limOn && owner === open) return say("The permissions password has to be different from the open password.", "warn");
    const want = { open, limits: limOn, print: limOn ? $("qsPrPrint").checked : true,
                   copy: limOn ? $("qsPrCopy").checked : true, edit: limOn ? $("qsPrEdit").checked : true };
    say("Making the protected copy…");
    const { bytes, st } = await source();
    const cur = st.encrypted ? (($("qsPrCur") || {}).value || "") : "";
    if (st.encrypted && !cur) return say("This PDF is already protected: type its permissions password under Remove Security first.", "warn");
    const got = await call("protect", { path: IN, out: OUT, open_password: open, owner_password: owner,
                                        allow_print: want.print, allow_copy: want.copy, allow_edit: want.edit,
                                        password: cur }, { [IN]: bytes });
    const out = await window.QSPy.readFile(OUT);
    say("Checking it with a second PDF reader…");
    want.pages = got.pages;
    // the source, as a reader sees it (protected: unlocked with its password)
    let src = bytes;
    if (st.encrypted) {
      await call("unprotect", { path: IN, out: OUT + ".src", password: cur });
      src = await window.QSPy.readFile(OUT + ".src");
    }
    const bad = await checkProtected(out, want, src);
    if (bad.length) return say("The protected copy didn't check out (" + bad.join("; ") + "), so it wasn't saved.", "warn");
    const name = baseName() + " - protected.pdf";
    download(out, name);
    for (const id of ["qsPrOpen", "qsPrOpen2", "qsPrOwner", "qsPrOwner2", "qsPrCur"]) if ($(id)) $(id).value = "";
    say("Saved " + name + ". Checked by two PDF readers: " +
        (open ? "it needs the password to open" : "it opens without a password") +
        (limOn ? "; " + allowedText(want) + " without the permissions password" : "") +
        "; AES-256; " + got.pages + " pages. The PDF open here isn't changed.", "good");
    if (window.QSWeb && window.QSWeb.tell) window.QSWeb.tell("Saved " + name);
  }

  async function unprotect(keepWorking) {
    const pw = (box.querySelector("#qsPrCur") || {}).value || "";
    if (!pw) return say("Type this PDF's permissions password.", "warn");
    const { bytes } = await source();
    say("Removing the security…");
    const got = await call("unprotect", { path: IN, out: OUT, password: pw }, { [IN]: bytes });
    const out = await window.QSPy.readFile(OUT);
    say("Checking it with a second PDF reader…");
    let ok = false;
    try {
      const d = await pdfjsOpen(out);
      ok = d.numPages === got.pages && !(await d.getPermissions());
      await d.destroy();
    } catch (e) { ok = false; }
    if (!ok) return say("The unlocked copy didn't check out, so it wasn't saved.", "warn");
    box.querySelector("#qsPrCur").value = "";
    const name = baseName() + " - unlocked.pdf";
    if (keepWorking) {
      close();
      if (window.QSWeb && window.QSWeb.setName) window.QSWeb.setName(name);
      if (window.QSEdit && window.QSEdit.reloadBytes) await window.QSEdit.reloadBytes(out);
      else await app.open({ data: out });
      if (window.QSWeb && window.QSWeb.tell) window.QSWeb.tell("Unlocked. Save PDF saves it without a password.");
      return;
    }
    download(out, name);
    say("Saved " + name + " - no password, checked by two PDF readers (" + got.pages + " pages).", "good");
  }

  // ---- Split ----------------------------------------------------------
  function plan(n, mode, val, marks) {
    // what the parts will be, for the line under the choice (Python makes
    // and checks the real ones)
    if (mode === "every") {
      const k = Math.max(1, parseInt(val, 10) || 0);
      if (!(parseInt(val, 10) >= 1)) return { err: "Type how many pages go in each file." };
      const out = [];
      for (let s = 1; s <= n; s += k) out.push([s, Math.min(n, s + k - 1)]);
      return { parts: out };
    }
    if (mode === "marks") {
      if (!marks.length) return { err: "This PDF has no bookmarks to split at." };
      const at = marks.map((m) => m.page);
      if (at[0] > 1) at.unshift(1);
      const out = [];
      at.forEach((s, i) => { const e = i + 1 < at.length ? at[i + 1] - 1 : n; if (e >= s) out.push([s, e]); });
      return { parts: out };
    }
    const out = [];
    for (const part of String(val || "").trim().split(/[,;\s]+/).filter(Boolean)) {
      const m = /^(\d*)\s*[-–]\s*(\d*)$|^(\d+)$/.exec(part);
      if (!m) return { err: "'" + part + "' isn't a page or a range like 4-9." };
      const a = m[3] ? +m[3] : +(m[1] || 1), b = m[3] ? +m[3] : +(m[2] || n);
      if (a < 1 || b < 1 || a > n || b > n) return { err: part + ": this PDF has pages 1 to " + n + "." };
      if (b < a) return { err: part + ": the first page comes first (" + b + "-" + a + ")." };
      out.push([a, b]);
    }
    if (!out.length) return { err: mode === "extract" ? "Type the pages, e.g. 2, 5-7." : "Type the pages, e.g. 1-3, 4-9, 10." };
    return { parts: out };
  }
  const span = (p) => (p[0] === p[1] ? String(p[0]) : p[0] + "-" + p[1]);

  function splitTab(body) {
    const st = info || {};
    const n = st.pages || (app.pdfDocument ? app.pdfDocument.numPages : 0);
    const marks = st.bookmarks || [];
    body.innerHTML =
      (st.encrypted ? "<div class='state locked'>This PDF is protected. Remove Security first (Password tab; " +
        "it needs the permissions password), then split the unlocked copy - so no part is saved without " +
        "a password the original had.</div>" : "") +
      "<div class='state'>Splits this " + n + "-page PDF into new files; the PDF open here stays as it is. " +
      "Your edits go into the new files, as Save PDF writes them.</div>" +
      "<fieldset><legend>Split</legend>" +
      "<label class='ck'><input type='radio' name='qsSpMode' value='every' checked> Every " +
      "<input type='number' id='qsSpEvery' min='1' max='" + n + "' value='1' inputmode='numeric' aria-label='Pages in each file'> pages</label>" +
      "<label class='ck'><input type='radio' name='qsSpMode' value='marks'" + (marks.length ? "" : " disabled") + "> " +
      "At each top-level bookmark" + (marks.length ? " (" + marks.length + ")" : " (this PDF has none)") + "</label>" +
      "<label class='ck'><input type='radio' name='qsSpMode' value='ranges'> Page ranges, one file each</label>" +
      "<div class='sub'><input type='text' id='qsSpRanges' placeholder='e.g. 1-3, 4-9, 10' inputmode='text' autocomplete='off'></div>" +
      "<label class='ck'><input type='radio' name='qsSpMode' value='extract'> Extract pages into one file</label>" +
      "<div class='sub'><input type='text' id='qsSpExtract' placeholder='e.g. 2, 5-7' autocomplete='off'></div>" +
      "<div class='hint' id='qsSpPlan'></div>" +
      "<div class='row'><button class='b go' data-a='split'>Split</button></div></fieldset>" +
      "<div id='qsSpOut'></div>";
    const $ = (id) => body.querySelector("#" + id);
    const mode = () => (body.querySelector("input[name=qsSpMode]:checked") || {}).value;
    const val = () => ({ every: $("qsSpEvery").value, ranges: $("qsSpRanges").value,
                         extract: $("qsSpExtract").value }[mode()]);
    const show = () => {
      const p = plan(n, mode(), val(), marks);
      $("qsSpPlan").textContent = p.err || (mode() === "extract"
        ? "1 file with " + p.parts.reduce((s, q) => s + q[1] - q[0] + 1, 0) + " page(s): " + p.parts.map(span).join(", ")
        : p.parts.length + " file" + (p.parts.length > 1 ? "s" : "") + ": pages " +
          p.parts.slice(0, 12).map(span).join(", ") + (p.parts.length > 12 ? ", …" : ""));
      $("qsSpPlan").style.color = p.err ? "#b3261e" : "";
      body.querySelector("[data-a=split]").textContent = mode() === "extract" ? "Extract" : "Split";
    };
    for (const r of body.querySelectorAll("input[name=qsSpMode]")) r.onchange = show;
    // typing in a box picks its choice
    for (const [id, m] of [["qsSpEvery", "every"], ["qsSpRanges", "ranges"], ["qsSpExtract", "extract"]]) {
      $(id).addEventListener("input", () => { body.querySelector("input[value=" + m + "]").checked = true; show(); });
      $(id).addEventListener("focus", () => { body.querySelector("input[value=" + m + "]").checked = true; show(); });
    }
    body.querySelector("[data-a=split]").onclick = () => run(() => split(mode(), val(), n, marks));
    show();
    if (made.length) showParts();
  }

  async function split(mode, val, n, marks) {
    const p = plan(n, mode, val, marks);
    if (p.err) return say(p.err, "warn");
    const { bytes, st } = await source();
    if (st.encrypted) return say("This PDF is protected: Remove Security first (Password tab), then split the unlocked copy.", "warn");
    made = [];
    const base = baseName();
    let files;
    say(mode === "extract" ? "Extracting the pages…" : "Splitting…");
    if (mode === "extract") {
      const got = await call("extract_part", { path: IN, out: OUT, pages: val }, { [IN]: bytes });
      files = [{ name: base + " - pages " + p.parts.map(span).join(", ") + ".pdf", path: OUT, pages: got.pages }];
    } else {
      const args = { path: IN, out_dir: PARTS, base, zip_path: ZIP };
      if (mode === "every") args.every = parseInt(val, 10);
      else if (mode === "marks") args.by_bookmarks = true;
      else args.ranges = val;
      const got = await call("split_parts", args, { [IN]: bytes });
      files = got.parts.map((q) => {
        const pages = [];
        for (let i = q.first; i <= q.last; i++) pages.push(i);
        return { name: q.name, path: q.path, pages };
      });
    }
    // PDF.js reads each part against the PDF it came from, page by page
    say("Checking " + (files.length > 1 ? "the " + files.length + " files" : "it") + " with a second PDF reader…");
    const src = await pdfjsOpen(bytes);
    try {
      for (const f of files) {
        f.bytes = await window.QSPy.readFile(f.path);
        const bad = await checkPart(f.bytes, src, f.pages);
        if (bad) { made = []; return say(f.name + " didn't check out (" + bad + "), so nothing was saved.", "warn"); }
      }
    } finally { await src.destroy(); }
    made = files;
    if (files.length > 1) made.zip = await window.QSPy.readFile(ZIP);
    showParts();
    if (files.length === 1) download(files[0].bytes, files[0].name);
    say((files.length === 1 ? "Saved " + files[0].name + "." : files.length + " files made: save them one by one, or all in a .zip.") +
        " Each checked page by page against this PDF by two PDF readers.", "good");
  }

  function showParts() {
    const out = box && box.querySelector("#qsSpOut");
    if (!out) return;
    if (made.length < 2) { out.innerHTML = ""; return; }
    out.innerHTML = "<fieldset><legend>The files</legend><div class='row'>" +
      "<button class='b go' data-a='zip'>Save all (" + made.length + " files, .zip)</button></div>" +
      "<ul class='parts'>" + made.map((f, i) => "<li><span>" + esc(f.name) + " - " + f.pages.length + " page" +
        (f.pages.length > 1 ? "s" : "") + "</span><button class='b' data-i='" + i + "'>Save</button></li>").join("") +
      "</ul></fieldset>";
    out.querySelector("[data-a=zip]").onclick = () => download(made.zip, baseName() + " - split.zip", "application/zip");
    for (const b of out.querySelectorAll("button[data-i]")) {
      b.onclick = () => { const f = made[+b.dataset.i]; download(f.bytes, f.name); };
    }
  }

  // ---- the window -----------------------------------------------------
  function run(fn) {
    if (busy) return;
    setBusy(true);
    Promise.resolve().then(fn).catch((e) => {
      console.error("protect:", e);
      say((e && e.message) || "That didn't work.", "warn");
    }).finally(() => setBusy(false));
  }

  function showTab(t) {
    tab = t;
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.classList.toggle("on", b.dataset.t === t);
    const body = box.querySelector(".body");
    (t === "split" ? splitTab : passwordTab)(body);
  }

  function close() {
    if (box) { box.remove(); box = null; }
    made = [];
  }

  async function open(t) {
    if (!app || !app.pdfDocument) {
      if (W().tell) W().tell("Open a PDF first.");
      return;
    }
    if (window.QSEdit && window.QSEdit.setTool && window.QSEdit.tool && window.QSEdit.tool()) window.QSEdit.setTool(null);
    close();
    box = document.createElement("div");
    box.id = "qsProtect";
    box.innerHTML = "<div class='box' role='dialog' aria-label='Password and Split'><div class='tabs'>" +
      "<button data-t='password'>Password</button><button data-t='split'>Split</button>" +
      "<button class='x' data-a='close'>Close</button></div><div class='body'></div><div class='msg'></div>" +
      "<div class='foot'>Done on this device: the PDF and the passwords aren't sent anywhere.</div></div>";
    box.addEventListener("click", (e) => { if (e.target === box && !busy) close(); });
    document.body.appendChild(box);
    box.querySelector("[data-a=close]").onclick = () => { if (!busy) close(); };
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.onclick = () => { if (!busy) { say(""); showTab(b.dataset.t); } };
    tab = t || tab;
    box.querySelector(".body").innerHTML = "<div class='state'>Reading the PDF…</div>";
    for (const b of box.querySelectorAll(".tabs [data-t]")) b.classList.toggle("on", b.dataset.t === tab);
    setBusy(true);
    try {
      await state();
      say("");
    } catch (e) {
      console.error("protect:", e);
      say((e && e.message) || "The PDF couldn't be read.", "warn");
      info = null;
    } finally {
      setBusy(false);
    }
    if (box) showTab(tab);
  }

  // ---- where it is reached --------------------------------------------
  // Beside Pages on the edit bar (the iPad's side rail, the phone's bottom
  // bar), in the phone's More sheet after Pages, and in the Pages window.
  function addButton() {
    const pages = document.getElementById("qsEditPages");
    if (!pages || document.getElementById("qsEditProtect")) return !!pages;
    const b = document.createElement("button");
    b.type = "button";
    b.id = "qsEditProtect";
    b.title = "Password protect, remove security, split or extract pages";
    b.innerHTML = ICON + "<span>Password &amp; Split</span>";
    b.addEventListener("click", () => open("password"));
    pages.after(b);
    return true;
  }
  function addToMore(sheet) {
    const box0 = sheet.querySelector(".sheet");
    if (!box0 || box0.querySelector("[data-qs-protect]")) return;
    const pagesItem = [...box0.querySelectorAll("button.item")].find((x) => (window.QSLang ? window.QSLang.english(x) : x.textContent) === "Pages");
    for (const [t, tip, what] of [["Password & Split", "Password protect, remove security, split or extract", "password"]]) {
      const b = document.createElement("button");
      b.type = "button"; b.className = "item"; b.textContent = t; b.title = tip;
      b.dataset.pdf = "1"; b.dataset.qsProtect = what;
      b.addEventListener("click", () => { sheet.hidden = true; open(what); });
      if (pagesItem) pagesItem.after(b); else box0.appendChild(b);
    }
  }
  function addToPages(win) {
    const bar = win.querySelector(".bar");
    if (!bar || bar.querySelector("[data-a=qssplit]")) return;
    const b = document.createElement("button");
    b.dataset.a = "qssplit";
    b.textContent = "Split or extract…";
    b.title = "Save pages as new files: every few pages, at bookmarks, or the pages you type";
    b.addEventListener("click", () => {
      win.remove();                       // its own Cancel: nothing applied
      open("split");
    });
    const file = bar.querySelector("[data-a=file]");
    if (file) file.after(b); else bar.appendChild(b);
    addExtract(win, bar, b);
  }

  // Extract: the pages ticked in the Pages window (or, with none ticked,
  // the picked one) saved as a new PDF - in the order and turned the way
  // they are shown. Nothing is applied to the PDF open here.
  function span1(nums) {                 // [2, 3, 4, 7] -> "2-4, 7"
    const out = [];
    for (let i = 0; i < nums.length; i++) {
      let j = i;
      while (j + 1 < nums.length && nums[j + 1] === nums[j] + 1) j++;
      out.push(j > i ? nums[i] + "-" + nums[j] : String(nums[i]));
      i = j;
    }
    return out.join(", ");
  }
  function addExtract(win, bar, after) {
    const E = () => window.QSEdit || {};
    const picks = () => {
      const plan = (E().pagesPlan && E().pagesPlan()) || [];
      const ticked = plan.filter((p) => p.sel);
      if (ticked.length) return ticked;
      const one = E().pagesPicked && E().pagesPicked();
      return one ? [one] : [];
    };
    const x = document.createElement("button");
    x.dataset.a = "qsextract";
    x.title = "Save the ticked pages as a new PDF, as they are shown here. This PDF stays as it is.";
    const msg = document.createElement("div");
    msg.className = "xmsg";
    msg.setAttribute("role", "status");
    bar.before(msg);
    const tell = (t, kind) => {
      msg.textContent = t || "";
      msg.classList.toggle("warn", kind === "warn");
      msg.classList.toggle("good", kind === "good");
    };
    const label = () => {
      const n = ((E().pagesPlan && E().pagesPlan()) || []).filter((p) => p.sel).length;
      x.textContent = n ? "Extract " + n + " page" + (n > 1 ? "s" : "") : "Extract picked page";
    };
    win.addEventListener("qspagesticked", label);
    label();
    x.addEventListener("click", async () => {
      if (busy) return;
      const got = picks();
      if (!got.length) return tell("Tick the pages to extract first.", "warn");
      if (got.some((p) => p.from === undefined)) {
        return tell("A new or inserted page isn't in this PDF yet. Apply first, then extract it.", "warn");
      }
      busy = true; x.disabled = true; note = tell;
      try {
        tell("Extracting…");
        const { bytes, st } = await source();
        if (st.encrypted) {
          return tell("This PDF is protected: Remove Security first (Password & Split), then extract from the unlocked copy.", "warn");
        }
        const res = await call("extract_picked", { path: IN, out: OUT,
          picks: got.map((p) => ({ page: p.from + 1, rotate: p.rotate || 0 })) }, { [IN]: bytes });
        const out = await window.QSPy.readFile(OUT);
        // PDF.js reads it against the PDF it came from: the pages, and how each is turned
        tell("Checking it with a second PDF reader…");
        const src = await pdfjsOpen(bytes);
        let bad;
        try {
          bad = await checkPart(out, src, res.pages);
          if (!bad) {
            const d = await pdfjsOpen(out);
            try {
              for (let k = 0; k < res.pages.length && !bad; k++) {
                const have = (await d.getPage(k + 1)).rotate;
                if (((have % 360) + 360) % 360 !== res.rotations[k]) bad = "its page " + (k + 1) + " isn't turned as shown";
              }
            } finally { await d.destroy(); }
          }
        } finally { await src.destroy(); }
        if (bad) return tell("The extracted pages didn't check out (" + bad + "), so nothing was saved.", "warn");
        const which = span1(res.pages);
        const name = baseName() + (which.length > 40 ? " - " + res.pages.length + " pages"
          : " - page" + (res.pages.length > 1 ? "s " : " ") + which) + ".pdf";
        download(out, name);
        tell("Saved " + name + " (" + res.pages.length + " page" + (res.pages.length > 1 ? "s" : "") +
             "), checked page by page by two PDF readers. This PDF is unchanged.", "good");
      } catch (e) {
        console.error("extract:", e);
        tell((e && e.message) || "That didn't work.", "warn");
      } finally { busy = false; x.disabled = false; note = null; }
    });
    after.after(x);
  }

  function start() {
    app = window.PDFViewerApplication;
    css();
    if (!addButton()) {
      const t = setInterval(() => { if (addButton()) clearInterval(t); }, 300);
      setTimeout(() => clearInterval(t), 20000);
    }
    const seen = (n) => {
      if (n.id === "qsMore") addToMore(n);
      else if (n.id === "qsPages") addToPages(n);
    };
    const more = document.getElementById("qsMore");
    if (more) addToMore(more);
    new MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) if (n.nodeType === 1) seen(n);
    }).observe(document.body, { childList: true });
    app.eventBus.on("documentloaded", () => { info = null; infoFor = null; made = []; });
  }

  window.QSProtect = { open, close };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("protect:", e));
  });
})();
