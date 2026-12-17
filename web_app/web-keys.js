// QuantiSheet on the web - the keys the desktop and the website name
// (Dec 16, a buyer's test of 1.1.62-w8b: "F1 and Ctrl+K do nothing,
// though the site advertises both"):
//
//   F1                    the Features and How-To Guide, in a new tab
//                         (the plan stays open in this one)
//   Ctrl+K (Command+K     Command Search: type a few letters of any tool
//   on a Mac or an iPad)  and press Enter - every toolbar tool, the
//                         takeoff tools, Estimate's More tools (the
//                         calculators, crews, billing...) and the guide
//
// On a phone or tablet with no keyboard, the same tools are in the
// toolbar and More tools; Command Search is also QSCommands.open().
(function () {
  "use strict";
  const GUIDE = "../../help/QuantiSheet-Features-and-How-To.pdf";
  const GUIDE_ANDROID = "../../help/QuantiSheet-Features-and-How-To-Android.pdf";
  const MOST = 12;
  let box = null, shown = [], at = 0;

  // ---- what can be searched ---------------------------------------------
  // the editing buttons left out: Delete acts on a selection, Done and
  // the menu's own copies would only repeat
  const SKIP = /^(qsEditDelete|qsEditDone|qsEditMore|qsMoreTools|qsWebVersion)$/;
  const TAKEOFF = [["length", "Length"], ["area", "Area"], ["count", "Count"],
    ["cutout", "Cut-out"], ["calibrate", "Set Scale (Calibrate)"], ["erase", "Erase"],
    ["move", "Move a Corner"], ["copy", "Copy As"]];

  function words(t) {
    return String(t || "").replace(/\s+/g, " ").trim();
  }

  function commands() {
    const out = [], seen = new Set();
    const add = (label, where, run, also) => {
      label = words(label);
      const key = label.toLowerCase();
      if (!label || seen.has(key)) return;
      seen.add(key);
      out.push({ label, where: where || "", also: words(also), run });
    };
    add("Features & How-To Guide", "Help (F1)", openGuide, "help manual how to f1");
    if (window.QSSpace && window.QSSpace.setWheelZooms) {
      const on = window.QSSpace.wheelZooms();
      add(on ? "Mouse wheel scrolls (Ctrl+wheel zooms)" : "Mouse wheel zooms (no Ctrl needed)", "View",
          () => window.QSSpace.setWheelZooms(!on), "zoom scroll wheel mouse setting");
    }
    if (window.QSWeb && window.QSWeb.openSample) {
      add("Try Sample Floor Plan", "Help", () => window.QSWeb.openSample(), "practice drawing demo");
    }
    // the toolbar, the menus and the takeoff column: their own buttons
    for (const b of document.querySelectorAll("button[id^=qsWeb], button[id^=qsEdit]")) {
      if (SKIP.test(b.id) || b.closest("#qsCmd, #qsEst, #qsCalc")) continue;
      const where = b.id.startsWith("qsEdit") ? "Edit" : "";
      add(b.dataset.qsLabel || b.textContent, where, () => b.click(), b.title);
    }
    if (window.QSTakeoff) {
      for (const [tool, label] of TAKEOFF) {
        add("Takeoff: " + label, "Takeoff", () => takeoffTool(tool), tool);
      }
    }
    if (window.QSEstimate && window.QSEstimate.moreTools) {
      for (const t of window.QSEstimate.moreTools()) {
        add(t.label, "Estimate > More tools > " + t.group, () => window.QSEstimate.runMore(t.value), t.group);
      }
    }
    return out;
  }

  function takeoffTool(tool) {
    // Dec 16 (chief): a calculator window left open covered the drawing
    // the tool is for; it closes, as its own Close does
    const calc = document.getElementById("qsCalc");
    const shut = calc && calc.querySelector("[data-x=close]");
    if (shut) shut.click(); else if (calc) calc.remove();
    const T = window.QSTakeoff;
    if (T.open) T.open();
    if (T.use) T.use(tool);
  }

  // the words typed, each found in the name, where it is or what it does;
  // names that start with the first word come first
  function find(list, q) {
    const want = words(q).toLowerCase().split(" ").filter(Boolean);
    if (!want.length) return list.slice(0, MOST);
    const hit = [];
    for (const c of list) {
      const hay = (c.label + " " + c.where + " " + c.also).toLowerCase();
      if (!want.every((w) => hay.includes(w))) continue;
      const name = c.label.toLowerCase();
      const rank = name.startsWith(want[0]) ? 0
        : name.split(/[^a-z0-9]+/).some((w) => w.startsWith(want[0])) ? 1
          : name.includes(want[0]) ? 2 : 3;
      hit.push([rank, c]);
    }
    hit.sort((a, b) => a[0] - b[0]);
    return hit.slice(0, MOST).map((h) => h[1]);
  }

  // ---- the Guide ---------------------------------------------------------
  function openGuide() {
    const file = window.QSAndroid ? GUIDE_ANDROID : GUIDE;
    const url = new URL(file, document.baseURI).href;
    // a new tab keeps the plan open here; where no tab opens (a phone or
    // tablet app), the guide opens in the viewer as its button does
    let w = null;
    try { w = window.open(url, "_blank"); } catch (e) { w = null; }
    if (w) {
      try { w.opener = null; } catch (e) { /* another origin */ }
    } else if (window.QSWeb && window.QSWeb.openGuide) {
      window.QSWeb.openGuide();
    }
  }

  // ---- Command Search ----------------------------------------------------
  function css() {
    if (document.getElementById("qsCmdCss")) return;
    const s = document.createElement("style");
    s.id = "qsCmdCss";
    s.textContent =
      "#qsCmd{position:fixed;inset:0;z-index:300000;background:rgba(20,30,28,.45);display:flex;" +
      "justify-content:center;align-items:flex-start;padding-top:12vh}" +
      "#qsCmd .box{background:#fff;border-radius:8px;width:min(560px,94vw);box-shadow:0 10px 40px rgba(0,0,0,.3);" +
      "font:14px system-ui,-apple-system,sans-serif;color:#1d2b29;overflow:hidden}" +
      "#qsCmd input{box-sizing:border-box;width:100%;height:48px;border:0;border-bottom:1px solid #d5dedc;" +
      "padding:0 14px;font:16px system-ui,-apple-system,sans-serif;outline:none}" +
      "#qsCmd ul{list-style:none;margin:0;padding:4px 0;max-height:60vh;overflow:auto}" +
      "#qsCmd li{display:flex;align-items:baseline;gap:10px;padding:0 14px;min-height:40px;cursor:pointer}" +
      "#qsCmd li b{font-weight:600;padding:10px 0}#qsCmd li span{margin-left:auto;color:#4d5f5c;font-size:12px;text-align:right}" +
      "#qsCmd li.on{background:#e3f1ee}#qsCmd .none{padding:12px 14px;color:#4d5f5c}" +
      "#qsCmd .keys{padding:6px 14px;border-top:1px solid #e1e8e6;color:#4d5f5c;font-size:12px}";
    document.head.appendChild(s);
  }

  function open() {
    if (box) { box.querySelector("input").focus(); return; }
    css();
    const all = commands();
    box = document.createElement("div");
    box.id = "qsCmd";
    box.setAttribute("role", "dialog");
    box.setAttribute("aria-label", "Command Search");
    box.innerHTML = "<div class='box'><input type='text' placeholder='Search commands (a tool, a calculator, the guide…)' " +
      "aria-label='Search commands' autocomplete='off' spellcheck='false'><ul role='listbox'></ul>" +
      "<div class='keys'>Enter opens · ↑ ↓ choose · Esc closes · F1 the guide</div></div>";
    document.body.appendChild(box);
    const input = box.querySelector("input");
    const list = box.querySelector("ul");
    const draw = () => {
      shown = find(all, input.value);
      at = Math.min(at, Math.max(0, shown.length - 1));
      list.innerHTML = "";
      if (!shown.length) {
        const n = document.createElement("li");
        n.className = "none";
        n.textContent = "No command by that name.";
        list.appendChild(n);
        return;
      }
      shown.forEach((c, i) => {
        const li = document.createElement("li");
        li.setAttribute("role", "option");
        if (i === at) { li.className = "on"; li.setAttribute("aria-selected", "true"); }
        const b = document.createElement("b");
        b.textContent = c.label;
        const w = document.createElement("span");
        w.textContent = c.where;
        li.append(b, w);
        li.addEventListener("click", () => go(i));
        list.appendChild(li);
      });
      const on = list.querySelector("li.on");
      if (on && on.scrollIntoView) on.scrollIntoView({ block: "nearest" });
    };
    input.addEventListener("input", () => { at = 0; draw(); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); at = Math.min(at + 1, shown.length - 1); draw(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); at = Math.max(at - 1, 0); draw(); }
      else if (e.key === "Enter") { e.preventDefault(); go(at); }
      else if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); close(); }
    });
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    at = 0;
    draw();
    input.focus();
  }

  function close() {
    if (box) box.remove();
    box = null;
  }

  function go(i) {
    const c = shown[i];
    if (!c) return;
    close();
    try { c.run(); } catch (e) { console.error("command search:", e); }
  }

  // ---- the keys ------------------------------------------------------------
  function onKey(e) {
    const k = (e.key || "").toLowerCase();
    if (e.key === "F1" && !e.ctrlKey && !e.altKey && !e.metaKey) {
      e.preventDefault();
      e.stopPropagation();
      openGuide();
      return;
    }
    if (k === "k" && (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey) {
      e.preventDefault();
      e.stopPropagation();
      if (box) close(); else open();
    }
  }

  if (typeof module !== "undefined") {          // the tests
    module.exports = { find };
    return;
  }
  window.QSCommands = { open, close, commands, find, openGuide, isOpen: () => !!box };
  document.addEventListener("keydown", onKey, true);
  // F1 in some browsers opens their own help from "help" rather than keydown
  window.addEventListener("help", (e) => { e.preventDefault(); openGuide(); });
})();
