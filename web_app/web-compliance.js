// QuantiSheet on the web - Batch Compliance & Redaction (web, iPad, iPhone
// and Android), Dec 22.
//
// The desktop's Tools > Batch Compliance & Redaction, run here by the
// desktop's own code (app/compliance_batch.py through web-py.js and
// app/webapi_compliance.py). Pick several PDFs, tick the patterns (SSNs,
// card numbers, phone numbers, email addresses, dates), type words or
// regular expressions, and optionally Bates numbers, a retention stamp and
// Remove hidden information. Each file is redacted, written in full, read
// back and proven exactly as on the desktop; one that can't be proven never
// goes in "Redacted/": it is kept in its own "NOT PROVEN (do not send)"
// folder. The result is one zip: Redacted/ (the proven PDFs, manifest.json
// and compliance_manifest.pdf) and, if any, NOT PROVEN (do not send)/.
// Digital signing is desktop only.
//
// Before the zip is offered, PDF.js - a different reader from the one that
// wrote the files - opens every proven file and checks that none of the
// typed words can still be found in it. A failed check offers nothing.
//
// Nothing is uploaded: the PDFs and the words stay on this device.
(function () {
  "use strict";
  const ROOT = "/job/compliance", IN = ROOT + "/PDFs/", ZIP = ROOT + "/redacted.zip";
  // app/pii_detect.py's PATTERNS and PRESETS (tests/test_compliance_batch.py keeps them the same)
  const PATTERNS = ["SSNs", "Taxpayer IDs (EIN, TIN)", "Bank routing numbers", "Bank account numbers", "Credit card numbers", "Driver's license and ID numbers", "Dates of birth", "Phone numbers", "Email addresses", "Street addresses", "Patient dates (birth, admission, discharge, death)", "Medical record and health plan numbers", "Certificate and license numbers", "Vehicle IDs and plates", "Device serial numbers", "Web addresses (URLs)", "IP addresses", "Dates"];
  const PRESETS = {"construction-payroll": {"title": "Construction payroll and vendor files (WH-347, W-9, COI, lien waivers, ACH)", "patterns": ["SSNs", "Taxpayer IDs (EIN, TIN)", "Bank routing numbers", "Bank account numbers", "Credit card numbers", "Driver's license and ID numbers", "Dates of birth", "Phone numbers", "Email addresses", "Street addresses"], "keep": false}, "court-filing": {"title": "Court filing (FRCP 5.2): last 4 of SSNs, taxpayer IDs and account numbers, year of birth", "patterns": ["SSNs", "Taxpayer IDs (EIN, TIN)", "Bank account numbers", "Credit card numbers", "Dates of birth"], "keep": true}, "hipaa-safe-harbor": {"title": "HIPAA Safe Harbor (the identifiers that can be found automatically)", "patterns": ["Street addresses", "Patient dates (birth, admission, discharge, death)", "Phone numbers", "Email addresses", "SSNs", "Medical record and health plan numbers", "Bank account numbers", "Credit card numbers", "Certificate and license numbers", "Driver's license and ID numbers", "Vehicle IDs and plates", "Device serial numbers", "Web addresses (URLs)", "IP addresses"], "keep": false}, "public-records": {"title": "Public records release (FOIA and state open records: personal privacy)", "patterns": ["SSNs", "Taxpayer IDs (EIN, TIN)", "Bank routing numbers", "Bank account numbers", "Credit card numbers", "Driver's license and ID numbers", "Dates of birth", "Phone numbers", "Email addresses", "Street addresses"], "keep": false}};
  const ON = new Set(["SSNs", "Credit card numbers"]);
  const MAX_BYTES = 300 * 1024 * 1024;     // a phone's memory: about 300 MB a batch
  let box = null, busy = false, picked = [];

  function tell(t) { if (window.QSWeb && window.QSWeb.tell) window.QSWeb.tell(t); }
  function esc(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => (
      { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function css() {
    if (document.getElementById("qsComplianceCss")) return;
    const s = document.createElement("style");
    s.id = "qsComplianceCss";
    s.textContent =
      "#qsCompliance{position:fixed;inset:0;z-index:200001;background:rgba(20,30,28,.55);display:flex;" +
      "align-items:center;justify-content:center}" +
      "#qsCompliance .box{background:#fff;border-radius:10px;width:min(560px,96vw);max-height:94vh;overflow:auto;" +
      "box-sizing:border-box;padding:14px 16px calc(14px + env(safe-area-inset-bottom));" +
      "font:15px system-ui,-apple-system,sans-serif;color:#1d2b29}" +
      "#qsCompliance h2{margin:0 0 6px;font:700 17px system-ui,-apple-system,sans-serif}" +
      "#qsCompliance h3{margin:12px 0 4px;font:700 14px system-ui,-apple-system,sans-serif;color:#33443f}" +
      "#qsCompliance .note{font-size:13px;color:#4d5f5c;margin:4px 0 8px}" +
      "#qsCompliance label.row{display:block;margin:8px 0 4px;font-weight:600;font-size:13px;color:#4d5f5c}" +
      "#qsCompliance textarea,#qsCompliance input[type=text],#qsCompliance input[type=number]," +
      "#qsCompliance input[type=date]{box-sizing:border-box;min-height:40px;padding:4px 8px;" +
      "border:1px solid #9fb3af;border-radius:6px;font:16px system-ui,-apple-system,sans-serif;background:#fff}" +
      "#qsCompliance textarea{width:100%;height:64px;resize:vertical}" +
      "#qsCompliance .grid{display:flex;flex-wrap:wrap;gap:0 14px}" +
      "#qsCompliance .ck{display:flex;align-items:center;gap:8px;min-height:40px;font-size:15px;cursor:pointer}" +
      "#qsCompliance .ck input{width:22px;height:22px;margin:0;flex:none}" +
      "#qsCompliance .line{display:flex;flex-wrap:wrap;align-items:center;gap:6px 10px;margin-left:30px}" +
      "#qsCompliance .line input[type=number]{width:96px}#qsCompliance .line input[type=text]{width:230px}" +
      "#qsCompliance select{min-height:40px;border:1px solid #9fb3af;border-radius:6px;font:16px system-ui,-apple-system,sans-serif;background:#fff}" +
      "#qsCompliance #qsCbOperator{width:100%}" +
      "#qsCompliance .files{font-size:14px;margin:4px 0}" +
      "#qsCompliance .msg{min-height:22px;margin:8px 0;font-size:15px;white-space:pre-line}" +
      "#qsCompliance .msg.bad{color:#b3261e;font-weight:600}#qsCompliance .msg.good{color:#0e6a60;font-weight:600}" +
      "#qsCompliance ul.res{margin:4px 0 8px;padding-left:18px;font-size:14px}" +
      "#qsCompliance ul.res li.bad{color:#b3261e}" +
      "#qsCompliance .bar{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end;margin-top:6px}" +
      "#qsCompliance .bar button,#qsCompliance button.pick{min-height:44px;padding:0 16px;border:1px solid #0e6a60;" +
      "border-radius:6px;background:#fff;color:#0e6a60;font:600 15px system-ui,-apple-system,sans-serif;cursor:pointer}" +
      "#qsCompliance .bar button.go{background:#0e6a60;color:#fff}" +
      "#qsCompliance button:disabled{opacity:.45;cursor:default}" +
      "@media (max-width:699px){#qsCompliance{align-items:flex-end}#qsCompliance .box{width:100%;max-height:100%;" +
      "border-radius:14px 14px 0 0;padding-top:calc(14px + env(safe-area-inset-top))}" +
      "#qsCompliance .line{margin-left:0}}";
    document.head.appendChild(s);
  }

  function ck(name, label, on) {
    return "<label class='ck'><input type='checkbox' data-k='" + esc(name) + "'" + (on ? " checked" : "") +
      "> " + esc(label) + "</label>";
  }

  function build() {
    css();
    box = document.createElement("div");
    box.id = "qsCompliance";
    const today = new Date();
    const later = new Date(today.getFullYear() + 7, today.getMonth(), today.getDate());
    const iso = (d) => d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" +
      String(d.getDate()).padStart(2, "0");
    box.innerHTML = "<div class='box' role='dialog' aria-modal='true' aria-labelledby='qsComplianceTitle'>" +
      "<h2 id='qsComplianceTitle'>Batch Compliance &amp; Redaction</h2>" +
      "<div class='note'>Redacts several PDFs at once, then reads each one back to prove the words are gone. " +
      "You get one zip: the redacted PDFs, and a report listing every file with its SHA-256. Any file that " +
      "can't be proven is kept apart in a \"NOT PROVEN (do not send)\" folder, never with the proven ones.</div>" +
      "<button type='button' class='pick' data-a='pick'>Choose PDFs…</button>" +
      "<input type='file' accept='application/pdf,.pdf' multiple hidden data-a='input'>" +
      "<div class='files' data-a='files'>No PDFs chosen.</div>" +
      "<h3>What to redact</h3>" +
      "<label class='row' for='qsCbPreset'>Preset</label><select id='qsCbPreset' data-v='preset'>" +
      "<option value=''>None (pick below)</option>" +
      Object.keys(PRESETS).map((k) => "<option value='" + k + "'>" + esc(PRESETS[k].title) + "</option>").join("") +
      "</select><div class='grid'>" +
      PATTERNS.map((p) => ck("p:" + p, p, ON.has(p))).join("") + "</div>" +
      ck("keep", "Keep the last 4 digits of SSNs, taxpayer IDs, account and card numbers, and the year of birth (court filing, FRCP 5.2)") +
      "<label class='row' for='qsCbWords'>Words or phrases (one per line)</label>" +
      "<textarea id='qsCbWords' autocomplete='off' autocapitalize='off' spellcheck='false' " +
      "placeholder='Jane Smithers'></textarea>" +
      "<label class='row' for='qsCbRegex'>Regular expressions (one per line, optional)</label>" +
      "<textarea id='qsCbRegex' autocomplete='off' autocapitalize='off' spellcheck='false' " +
      "placeholder='\\bEMP-\\d{5}\\b'></textarea>" +
      "<div class='grid'>" + ck("case", "Match case") + ck("partial", "Words may be part of longer words") + "</div>" +
      "<h3>Stamps and clean-up</h3>" +
      ck("bates", "Bates numbers, continuous across the batch") +
      "<div class='line'><label>Prefix <input type='text' data-v='prefix' value='DOC' aria-label='Bates prefix'></label>" +
      "<label>First <input type='number' data-v='start' value='1' min='0' aria-label='First Bates number'></label>" +
      "<label>Digits <input type='number' data-v='digits' value='6' min='1' max='12' aria-label='Bates digits'></label></div>" +
      ck("retain", "Retention stamp on every page") +
      "<div class='line'><input type='text' data-v='rlabel' value='Retain until {retain_until}' " +
      "aria-label='Retention stamp words' title='{retain_until} is the date, {date} today, {operator} who ran it'>" +
      "<input type='date' data-v='until' value='" + iso(later) + "' aria-label='Retention date'>" +
      "<select data-v='pos' aria-label='Stamp position'>" +
      ["bottom-left", "bottom-center", "bottom-right", "top-left", "top-center", "top-right"].map((p) =>
        "<option value='" + p + "'>" + p.replace("-", " ").replace(/^./, (c) => c.toUpperCase()) + "</option>").join("") +
      "</select></div>" +
      "<label class='row' for='qsCbOperator'>Operator (written in the report)</label>" +
      "<input type='text' id='qsCbOperator' data-v='operator' autocomplete='name' placeholder='Your name'>" +
      ck("sanitize", "Remove hidden information (properties, scripts, attachments, hidden text) and prove it", true) +
      ck("strip", "Also remove QuantiSheet job data (scales, takeoff)") +
      ck("scans", "Accept scanned pages with no text (their words can't be checked; reading scans with OCR is in the desktop app)") +
      "<div class='msg' data-a='msg' role='status' aria-live='polite'></div><ul class='res' data-a='res' hidden></ul>" +
      "<div class='bar'><button type='button' data-a='close'>Close</button>" +
      "<button type='button' data-a='zip' hidden>Save the zip again</button>" +
      "<button type='button' class='go' data-a='run'>Redact and prove</button></div>" +
      "<div class='note'>Done on this device: the PDFs and the words aren't sent anywhere.</div></div>";
    document.body.appendChild(box);
    const $ = (s) => box.querySelector(s);
    $("[data-v=preset]").addEventListener("change", (e) => {
      const p = PRESETS[e.target.value];
      if (!p) return;
      for (const name of PATTERNS) box.querySelector("[data-k=\"p:" + name + "\"]").checked = p.patterns.includes(name);
      box.querySelector("[data-k=keep]").checked = p.keep;
    });
    const input = $("[data-a=input]");
    $("[data-a=pick]").onclick = () => { if (!busy) input.click(); };
    input.onchange = () => {
      picked = [...input.files].filter((f) => /\.pdf$/i.test(f.name) || f.type === "application/pdf");
      input.value = "";
      showFiles();
    };
    $("[data-a=close]").onclick = () => { if (!busy) close(); };
    box.addEventListener("click", (e) => { if (e.target === box && !busy) close(); });
    $("[data-a=run]").onclick = run;
    for (const k of ["bates", "retain", "sanitize"]) $("[data-k=" + k + "]").onchange = enable;
    enable();
  }

  function enable() {
    const on = (k) => box.querySelector("[data-k=" + k + "]").checked;
    for (const k of ["prefix", "start", "digits"]) box.querySelector("[data-v=" + k + "]").disabled = !on("bates");
    for (const k of ["rlabel", "until", "pos"]) box.querySelector("[data-v=" + k + "]").disabled = !on("retain");
    box.querySelector("[data-k=strip]").disabled = !on("sanitize");
  }

  function showFiles() {
    const el = box.querySelector("[data-a=files]");
    const mb = picked.reduce((n, f) => n + f.size, 0) / 1048576;
    el.textContent = picked.length ? picked.length + " PDF" + (picked.length > 1 ? "s" : "") + " chosen (" +
      (mb < 0.1 ? "<0.1" : mb.toFixed(1)) + " MB): " + picked.slice(0, 6).map((f) => f.name).join(", ") +
      (picked.length > 6 ? ", …" : "") : "No PDFs chosen.";
  }

  function say(t, kind) {
    const m = box && box.querySelector("[data-a=msg]");
    if (!m) return;
    m.textContent = t || "";
    m.classList.toggle("bad", kind === "bad");
    m.classList.toggle("good", kind === "good");
  }

  function setBusy(on) {
    busy = on;
    for (const b of box.querySelectorAll("button")) b.disabled = on;
  }

  function download(bytes, name) {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
    a.download = name;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 4000);
  }

  // the options as app/webapi_compliance.py takes them
  function job() {
    const v = (k) => box.querySelector("[data-v=" + k + "]").value;
    const on = (k) => box.querySelector("[data-k=\"" + k + "\"]").checked;
    const lines = (id) => document.getElementById(id).value.split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
    const rules = { keywords: lines("qsCbWords"), regexes: lines("qsCbRegex"),
                    patterns: PATTERNS.filter((p) => on("p:" + p)),
                    case: on("case"), whole_word: !on("partial"), keep_partial: on("keep"),
                    preset: v("preset") || null };
    const options = { sanitize: on("sanitize"), strip_job: on("sanitize") && on("strip"), allow_scans: on("scans") };
    if (on("bates")) {
      if (!v("prefix").trim()) throw new Error("Type a Bates prefix (such as DOC).");
      Object.assign(options, { bates_prefix: v("prefix").trim(), bates_start: +v("start") || 0,
                               bates_digits: +v("digits") || 6 });
    }
    if (on("retain")) {
      if (!/^\d{4}-\d{2}-\d{2}$/.test(v("until"))) throw new Error("Pick the retention date.");
      Object.assign(options, { retain_until: v("until"), stamp_text: v("rlabel") || "Retain until {retain_until}",
                               stamp_position: v("pos") });
    }
    if (v("operator").trim()) options.operator = v("operator").trim();
    return { rules, options };
  }

  // names as the files are written in the engine: no folders, each once
  function names(files) {
    const used = new Set(), out = [];
    for (const f of files) {
      let n = String(f.name || "document.pdf").replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").replace(/^\.+/, "") || "document.pdf";
      if (!/\.pdf$/i.test(n)) n += ".pdf";
      const stem = n.replace(/\.pdf$/i, "");
      for (let k = 2; used.has(n.toLowerCase()); k++) n = stem + " (" + k + ").pdf";
      used.add(n.toLowerCase());
      out.push(n);
    }
    return out;
  }

  // PDF.js reads each proven file and must not find a typed word in it
  async function secondReader(paths, words) {
    const want = words.filter((w) => w.length >= 3).map((w) => w.toLowerCase());
    const left = [];
    if (!want.length || !window.pdfjsLib) return left;
    for (const p of paths) {
      const bytes = await window.QSPy.readFile(p);
      const task = window.pdfjsLib.getDocument({ data: bytes.slice(0), isEvalSupported: false });
      const pdf = await task.promise;
      try {
        let text = "";
        for (let n = 1; n <= pdf.numPages; n++) {
          const tc = await (await pdf.getPage(n)).getTextContent();
          text += " " + tc.items.map((i) => i.str).join(" ");
        }
        const info = await pdf.getMetadata().catch(() => null);
        if (info && info.info) text += " " + Object.values(info.info).join(" ");
        text = text.toLowerCase().replace(/\s+/g, " ");
        if (want.some((w) => text.includes(w))) left.push(p.split("/").pop());
      } finally { await pdf.destroy(); }
    }
    return left;
  }

  let lastZip = null;
  async function run() {
    if (busy) return;
    const res = box.querySelector("[data-a=res]");
    res.hidden = true; res.innerHTML = "";
    box.querySelector("[data-a=zip]").hidden = true;
    let j;
    try {
      j = job();
    } catch (e) { say(e.message, "bad"); return; }
    if (!picked.length) { say("Choose the PDFs first.", "bad"); return; }
    if (!j.rules.patterns.length && !j.rules.keywords.length && !j.rules.regexes.length) {
      say("Tick a pattern or type at least one word or expression to redact.", "bad"); return;
    }
    const total = picked.reduce((n, f) => n + f.size, 0);
    if (total > MAX_BYTES) {
      say("Those PDFs come to " + Math.round(total / 1048576) + " MB, more than this device can work on at once " +
          "(about " + Math.round(MAX_BYTES / 1048576) + " MB). Do them in smaller groups, or use the desktop app.", "bad");
      return;
    }
    setBusy(true);
    try {
      if (!window.QSPy || !(window.QSRedact && await window.QSRedact.hasEngine())) {
        throw new Error("Batch redaction needs the PDF engine, which isn't in this build.");
      }
      say("Loading the redaction engine (first time only, about 25 MB)…");
      await window.QSPy.ready((t) => { if (t) say(t); });
      await window.QSPy.call("compliance_prepare", {});
      const files = {}, ns = names(picked);
      for (let i = 0; i < picked.length; i++) {
        files[IN + ns[i]] = new Uint8Array(await picked[i].arrayBuffer());
      }
      say("Redacting and proving " + picked.length + " PDF" + (picked.length > 1 ? "s" : "") + "…");
      // let the message show before the engine holds the page
      await new Promise((r) => setTimeout(r, 30));
      const got = await window.QSPy.call("compliance_run", j, files);
      const proven = got.files.filter((f) => f.status === "proven");
      say("Checking the redacted files with a second PDF reader…");
      const left = await secondReader(proven.map((f) => f.output), j.rules.keywords);
      if (left.length) {
        throw new Error("The check with a second PDF reader still found a redacted word in " + left.join(", ") +
                        ", so nothing was saved.");
      }
      res.innerHTML = got.files.map((f) => "<li class='" + (f.status === "proven" ? "" : "bad") + "'><b>" +
        esc(f.status.toUpperCase()) + "</b> " + esc(f.source) +
        (f.bates_first ? " (" + esc(f.bates_first) + " - " + esc(f.bates_last) + ")" : "") +
        (f.reasons.length ? ": " + esc(f.reasons.join("; ")) : "") + "</li>").join("");
      res.hidden = false;
      lastZip = await window.QSPy.readFile(ZIP);
      download(lastZip, "Redacted PDFs.zip");
      const s = got.summary;
      if (s.all_proven) {
        say("Every file is proven (" + s.files + "). Saved Redacted PDFs.zip with the report " +
            "(compliance_manifest.pdf) and manifest.json.", "good");
      } else {
        say(s.proven + " of " + s.files + " proven. Saved Redacted PDFs.zip: only its Redacted folder is proven; " +
            "don't send the files in its \"NOT PROVEN (do not send)\" folder. The reasons are below and in the report.", "bad");
      }
      const again = box.querySelector("[data-a=zip]");
      again.hidden = false;
      again.onclick = () => { if (lastZip) download(lastZip, "Redacted PDFs.zip"); };
    } catch (e) {
      console.error("compliance:", e);
      say((e && e.message) || "That didn't work.", "bad");
    } finally {
      setBusy(false);
      if (box) enable();
    }
  }

  function open() {
    if (window.QSRedact && window.QSRedact.close) window.QSRedact.close();
    if (!box) build();
    box.hidden = false;
  }
  function close() { if (box) { box.remove(); box = null; picked = []; lastZip = null; } }

  // ---- where it is reached ---------------------------------------------
  // Search & Redact has a "Many PDFs at once" button (web-redact.js), and
  // the phone's More sheet has Batch Redact after Find & Redact or Pages.
  function addToMore(sheet) {
    const b0 = sheet.querySelector(".sheet");
    if (!b0 || b0.querySelector("[data-qs-compliance]")) return;
    const items = [...b0.querySelectorAll("button.item")];
    const name = (x) => (window.QSLang ? window.QSLang.english(x) : x.textContent);
    const after = items.find((x) => name(x) === "Password & Split") || items.find((x) => name(x) === "Pages");
    const b = document.createElement("button");
    b.type = "button"; b.className = "item"; b.textContent = "Batch Redact";
    b.title = "Redact several PDFs at once and prove it, with Bates numbers and a report";
    b.dataset.qsCompliance = "1";
    b.addEventListener("click", () => { sheet.hidden = true; open(); });
    if (after) after.after(b); else b0.appendChild(b);
  }

  function start() {
    const more = document.getElementById("qsMore");
    if (more) addToMore(more);
    new MutationObserver((list) => {
      for (const m of list) for (const n of m.addedNodes) if (n.nodeType === 1 && n.id === "qsMore") addToMore(n);
    }).observe(document.body, { childList: true });
  }

  window.QSCompliance = { open, close, names };
  document.addEventListener("webviewerloaded", () => {
    window.PDFViewerApplication.initializedPromise.then(start)
      .catch((e) => console.error("compliance:", e));
  });
})();
