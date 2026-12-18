/* QuantiSheet on the web: error reports and anonymous usage statistics
 * (Dec 17, chief's Sentry and PostHog accounts). The same as the desktop's
 * Help > Send Error Reports Automatically and Help > Share Anonymous Usage
 * Statistics (app/errorreports.py, app/usagestats.py), for the browser and
 * the iPhone and iPad app that carry this build. Not in the Android app:
 * it has no network permission, so nothing could leave.
 *
 * Nothing is sent before a choice: the first time, a bar along the bottom
 * says what each sends, with OK (both on) and Choices (a tick for each).
 * Privacy Choices in the >> menu (and the phone's More sheet) changes it
 * later. The choice is kept in this browser (localStorage).
 *
 * Error reports (Sentry): an uncaught error's type, its message with paths,
 * file names, email addresses and money amounts taken out, and the names of
 * QuantiSheet's own script files in its trace. At most 5 a day.
 * Usage statistics (PostHog): "app opened" (version, phone/tablet/computer,
 * browser or app) and "feature used" with the id of QuantiSheet's own
 * button that was pressed, each once a visit, sent in one batch every
 * minute and when the page is left. A random id made for this browser, no
 * person profile, no place from the internet address.
 *
 * Never sent: the PDF or anything in it, file names, anything typed,
 * prices, names. Plain script, no inline markup (the page's security
 * policy); the two hosts are in cloudflare/site/app-csp.txt. */
(function () {
  "use strict";
  // The Android app has no network permission at all (guide_src_ios.txt):
  // nothing could be sent, so it isn't offered there.
  if (window.QSAndroid) {
    window.QSTelemetry = { off: true };
    return;
  }
  var KEY = "qsTelemetry";
  var SENTRY_KEY = "15bdfe5a8de9bd7615bb5fbb2fe085ae";
  var SENTRY_URL = "https://o4512614465404928.ingest.us.sentry.io/api/4512614467371008/envelope/" +
    "?sentry_version=7&sentry_key=" + SENTRY_KEY + "&sentry_client=quantisheet-web%2F1";
  var POSTHOG_KEY = "phc_zZ77f5Uj85DKP2fAzHXkSCDkTj5nJSSwWNNsbDnLNtWc";
  var POSTHOG_URL = "https://us.i.posthog.com/batch/";
  var PER_DAY = 5;
  var TEXT = {
    intro: "QuantiSheet can send its team error reports and anonymous usage " +
      "statistics, to fix problems and improve it. Never your PDF, file names, " +
      "anything you type or prices.",
    crash: ["Send error reports automatically",
      "After an error: what happened, the QuantiSheet version, the browser, and " +
      "where in the program it was."],
    usage: ["Share anonymous usage statistics",
      "Which buttons are used, the version, phone, tablet or computer, and a " +
      "random number made for this browser."],
    never: "Never sent: the PDF or anything in it, file names, anything you " +
      "type, prices, email addresses or your name."
  };

  // ---- the choice -------------------------------------------------------
  function load() {
    try { return JSON.parse(localStorage.getItem(KEY) || "{}") || {}; }
    catch (e) { return {}; }
  }
  function save(s) {
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* private mode */ }
  }
  var state = load();
  function asked() { return typeof state.crash === "boolean"; }
  function choose(crash, usage) {
    state.crash = !!crash;
    state.usage = !!usage;
    if (!state.id) state.id = randomId();
    save(state);
    if (!state.usage) queue.length = 0;
    else opened();
  }
  function randomId() {
    var b = new Uint8Array(16);
    (window.crypto || window.msCrypto).getRandomValues(b);
    return Array.prototype.map.call(b, function (x) { return ("0" + x.toString(16)).slice(-2); }).join("");
  }

  // ---- what this copy is --------------------------------------------------
  function version() {
    var me = document.querySelector("script[src*='web-qs.js']") ||
      document.querySelector("script[src*='web-telemetry.js']");
    try { return me ? new URL(me.src, document.baseURI).searchParams.get("v") || "" : ""; }
    catch (e) { return ""; }
  }
  function device() {
    var w = Math.min(screen.width, screen.height);
    var touch = navigator.maxTouchPoints > 1;
    if (touch && w < 600) return "phone";
    if (touch && (/iPad|Android/.test(navigator.userAgent) || /Mac/.test(navigator.platform))) return "tablet";
    return "computer";
  }
  function shell() {
    if (window.webkit && window.webkit.messageHandlers) return "ios app";
    return "browser";
  }
  function system() {
    var u = navigator.userAgent;
    if (/iPhone|iPad|iPod/.test(u) || (/Mac/.test(navigator.platform) && navigator.maxTouchPoints > 1)) return "iOS";
    if (/Android/.test(u)) return "Android";
    if (/Windows/.test(u)) return "Windows";
    if (/Mac/.test(u)) return "macOS";
    if (/CrOS/.test(u)) return "ChromeOS";
    if (/Linux/.test(u)) return "Linux";
    return "other";
  }
  function browser() {
    var u = navigator.userAgent;
    if (/Edg\//.test(u)) return "Edge";
    if (/Firefox\//.test(u)) return "Firefox";
    if (/Chrome\//.test(u)) return "Chrome";
    if (/Safari\//.test(u)) return "Safari";
    return "other";
  }

  // ---- taking out the user's own words ----------------------------------
  var FILE = /[^\s"'\\/:]+\.(?:pdf|xlsx?|xlsm|csv|dwg|dxf|docx?|zip|json|txt|png|jpe?g|tiff?|qs\w*)\b/gi;
  var PATH = /(?:[A-Za-z]:[\\/]|\\\\|\/(?:Users|home|mnt|var|private)\/)[^\n"'<>|*?]*/g;
  var URLS = /\b(?:blob:|data:|file:|https?:\/\/)[^\s"')]+/g;
  var MONEY = /\$\s?\d[\d,]*(?:\.\d+)?/g;
  var EMAIL = /[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g;
  function scrub(t) {
    t = String(t || "").slice(0, 2000)
      .replace(URLS, "[address]").replace(PATH, "[path]").replace(FILE, "[file]")
      .replace(MONEY, "$[amount]").replace(EMAIL, "[email removed]");
    // a message that named a file goes altogether
    if (/\[(?:file|path)\]/.test(t)) t = "[message removed: it named a file]";
    return t;
  }
  // a stack frame keeps only the name of one of the page's own scripts
  function ownFile(url) {
    try {
      var u = new URL(url, location.href);
      if (u.origin !== location.origin) return "[other]";
      var name = u.pathname.split("/").pop();
      return /^[\w.-]+\.m?js$/.test(name) ? name : "[other]";
    } catch (e) { return "[other]"; }
  }
  function frames(stack) {
    var out = [];
    String(stack || "").split("\n").forEach(function (line) {
      // Chrome: "at fn (url:line:col)"; Safari and Firefox: "fn@url:line:col"
      var m = /at (?:(.+?) \()?(.+?):(\d+):(\d+)\)?$/.exec(line.trim()) ||
              /^(.*?)@(.+?):(\d+):(\d+)$/.exec(line.trim());
      if (!m) return;
      var fn = (m[1] || "?").replace(/[^\w.$<>\[\] -]/g, "").slice(0, 80) || "?";
      out.unshift({ filename: ownFile(m[2]), "function": fn, lineno: +m[3], colno: +m[4],
                    in_app: ownFile(m[2]) !== "[other]" });
    });
    return out.slice(-50);
  }

  // ---- error reports (Sentry) ---------------------------------------------
  var sentThisVisit = {};
  function underLimit() {
    var today = new Date().toISOString().slice(0, 10);
    var d = state.day && state.day[0] === today ? state.day[1] : 0;
    if (d >= PER_DAY) return false;
    state.day = [today, d + 1];
    save(state);
    return true;
  }
  function report(err, kind) {
    try {
      if (!state.crash) return null;
      var type = (err && err.name) || "Error";
      var value = scrub(err && err.message !== undefined ? err.message : err);
      var sig = type + ":" + value;
      if (sentThisVisit[sig]) return null;
      sentThisVisit[sig] = 1;
      if (!underLimit()) return null;
      var id = randomId();
      var ev = {
        event_id: id, timestamp: Date.now() / 1000, platform: "javascript", level: "error",
        logger: "quantisheet-web", release: "quantisheet@" + (version() || "web"),
        environment: "production",
        tags: { edition: "web", device: device(), shell: shell(), os: system(),
                browser: browser(), kind: kind },
        user: { ip_address: null },
        request: { url: location.origin + location.pathname },
        exception: { values: [{ type: String(type).slice(0, 80), value: value,
          stacktrace: { frames: frames(err && err.stack) } }] }
      };
      var head = JSON.stringify({ event_id: id, sent_at: new Date().toISOString() });
      var body = head + "\n" + JSON.stringify({ type: "event" }) + "\n" + JSON.stringify(ev) + "\n";
      // text/plain: no extra round trip before it (Sentry's own browser
      // code does the same)
      return fetch(SENTRY_URL, { method: "POST", body: body, keepalive: true,
        headers: { "Content-Type": "text/plain;charset=UTF-8" } }).catch(function () {});
    } catch (e) { return null; }
  }
  window.addEventListener("error", function (e) {
    // a script or picture that didn't load has no error: nothing to say
    if (!e || !e.error) return;
    report(e.error, "error");
  });
  window.addEventListener("unhandledrejection", function (e) {
    var r = e && e.reason;
    if (!r || !(r instanceof Error)) return;      // a plain value says nothing
    report(r, "unhandled promise");
  });

  // ---- usage statistics (PostHog) ----------------------------------------
  var queue = [];
  var seen = {};
  function track(event, props) {
    if (!state.usage || queue.length > 300) return false;
    var p = { app: "quantisheet", platform: "web", version: version(), device: device(),
              shell: shell(), os: system(), browser: browser(),
              $geoip_disable: true, $process_person_profile: false, $lib: "quantisheet-web" };
    Object.keys(props || {}).forEach(function (k) { p[k] = props[k]; });
    queue.push({ event: event, properties: p, timestamp: new Date().toISOString() });
    return true;
  }
  function flush() {
    if (!queue.length || !state.usage) return null;
    var batch = queue.splice(0, queue.length);
    batch.forEach(function (e) { e.distinct_id = state.id; });
    try {
      return fetch(POSTHOG_URL, { method: "POST", keepalive: true,
        body: JSON.stringify({ api_key: POSTHOG_KEY, batch: batch }),
        headers: { "Content-Type": "text/plain;charset=UTF-8" } }).catch(function () {});
    } catch (e) { return null; }
  }
  var didOpen = false;
  function opened() {
    if (didOpen || !state.usage) return;
    didOpen = true;
    track("app opened");
    setTimeout(flush, 5000);
  }
  // the id of one of the page's own buttons: never anything a person typed
  var ID = /^[A-Za-z][A-Za-z_-]{1,40}$/;
  document.addEventListener("click", function (e) {
    if (!state.usage) return;
    var el = e.target && e.target.closest &&
      e.target.closest("button[id],a[id],[role=button][id],[role=menuitem][id]");
    if (!el || !ID.test(el.id) || seen[el.id]) return;
    seen[el.id] = 1;
    track("feature used", { feature: el.id });
  }, true);
  setInterval(flush, 60000);
  window.addEventListener("pagehide", flush);
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "hidden") flush();
  });

  // ---- the first-time bar and Privacy Choices ----------------------------
  function el(tag, props, css) {
    var e = document.createElement(tag);
    if (props) Object.keys(props).forEach(function (k) { e[k] = props[k]; });
    if (css) e.style.cssText = css;
    return e;
  }
  var BTN = "min-height:40px;padding:0 16px;border-radius:6px;border:1px solid #0e6a60;" +
    "font:600 14px system-ui,sans-serif;cursor:pointer";
  // on a phone or tablet the buttons are finger-sized (44), as everywhere
  // else in the touch layout; a mouse keeps the compact 40
  function touchSize() {
    if (document.getElementById("qsTelemetryTouch")) return;
    var st = el("style", { id: "qsTelemetryTouch" });
    st.textContent = "@media (pointer:coarse){#qsTelemetryBar button,#qsTelemetryOk," +
      "#qsTelemetryChoices,#qsTelemetrySave,[aria-label='Privacy Choices'] button{min-height:44px!important}}";
    document.head.appendChild(st);
  }
  function bar() {
    if (asked() || document.getElementById("qsTelemetryBar")) return;
    touchSize();
    var b = el("div", { id: "qsTelemetryBar", role: "region" },
      "position:fixed;left:8px;right:8px;bottom:8px;z-index:200000;display:flex;" +
      "flex-wrap:wrap;align-items:center;gap:10px;padding:10px 14px;background:#fff;" +
      "border:1px solid #d6e0de;border-radius:8px;box-shadow:0 2px 10px rgba(0,0,0,.18);" +
      "font:14px system-ui,sans-serif;color:#1d2b29");
    b.setAttribute("aria-label", "Error reports and usage statistics");
    var t = el("div", null, "flex:1 1 260px");
    t.textContent = TEXT.intro;
    var ok = el("button", { id: "qsTelemetryOk", type: "button" }, BTN + ";background:#0e6a60;color:#fff");
    ok.textContent = "OK";
    ok.addEventListener("click", function () { choose(true, true); b.remove(); });
    var more = el("button", { id: "qsTelemetryChoices", type: "button" }, BTN + ";background:#fff;color:#0e6a60");
    more.textContent = "Choices";
    more.addEventListener("click", function () { b.remove(); dialog(); });
    b.appendChild(t); b.appendChild(more); b.appendChild(ok);
    document.body.appendChild(b);
    room(b);
  }
  // while the bar is up, the Takeoff column (and the bottom of the page)
  // keep room for it, so it covers nothing (chief's retest, Dec 17)
  function room(b) {
    var st = document.getElementById("qsTelemetryRoom");
    if (!st) {
      st = el("style", { id: "qsTelemetryRoom" });
      st.textContent = "html body.qsTelemetryAsk:not(.qsTablet):not(.qsPhone) #qsTakeoffPanel" +
        "{padding-bottom:var(--qsTelemetryH,72px)!important}" +
        "html body.qsTelemetryAsk #viewerContainer{padding-bottom:var(--qsTelemetryH,72px)}";
      document.head.appendChild(st);
    }
    var set = function () {
      if (!b.isConnected) {
        if (document.body.classList.contains("qsTelemetryAsk")) document.body.classList.remove("qsTelemetryAsk");
        window.removeEventListener("resize", set);
        if (ro) ro.disconnect();
        if (mo) mo.disconnect();
        return;
      }
      // on an iPad or a phone, above the bottom controls (the phone's
      // tool row, the iPad's page and zoom pill) and right of the iPad's
      // tool rail, so none of them is covered while the bar is up
      var low = 0, left = 8;
      // (a phone's tool rows are along the bottom: the main one, or the
      // editing or Fill & Sign tools with their options strip)
      ["qsBottomBar", "qsPageCtl", "qsEditBar", "qsOptStrip", "qsSignBar"].forEach(function (id) {
        var n = document.getElementById(id);
        if (!n || getComputedStyle(n).display === "none") return;
        var r = n.getBoundingClientRect();
        if (!r.height || r.top < innerHeight / 3) return;     // a bar along the top or a rail
        if (r.bottom > innerHeight - 4 - r.height * 2) low = Math.max(low, innerHeight - r.top);
      });
      var rail = document.body.classList.contains("qsTablet") && document.getElementById("qsEditBar");
      if (rail && rail.offsetParent) {
        var rr = rail.getBoundingClientRect();
        if (rr.left < 4 && rr.height > innerHeight / 2) left = Math.round(rr.right) + 8;
      }
      var bot = (low ? Math.round(low) + 8 : 8) + "px";
      if (b.style.bottom !== bot) b.style.bottom = bot;
      if (b.style.left !== left + "px") b.style.left = left + "px";
      document.documentElement.style.setProperty("--qsTelemetryH", (b.offsetHeight + 16 + (low ? Math.round(low) : 0)) + "px");
      // only when it isn't there: adding it again still counts as a
      // change of the class, which would run this again and again
      if (!document.body.classList.contains("qsTelemetryAsk")) document.body.classList.add("qsTelemetryAsk");
    };
    var ro = window.ResizeObserver ? new ResizeObserver(set) : null;
    if (ro) ro.observe(b);
    var mo = window.MutationObserver ? new MutationObserver(set) : null;
    if (mo) mo.observe(document.body, { childList: true, attributes: true, attributeFilter: ["class"] });
    window.addEventListener("resize", set);
    set();
  }
  function dialog() {
    var old = document.getElementById("qsTelemetryDialog");
    if (old) old.remove();
    touchSize();
    var shade = el("div", { id: "qsTelemetryDialog" },
      "position:fixed;inset:0;z-index:200001;background:rgba(0,0,0,.35);display:flex;" +
      "align-items:center;justify-content:center;padding:12px");
    var box = el("div", { role: "dialog" },
      "background:#fff;border-radius:10px;max-width:460px;width:100%;padding:18px;" +
      "font:14px system-ui,sans-serif;color:#1d2b29;box-sizing:border-box");
    box.setAttribute("aria-modal", "true");
    box.setAttribute("aria-label", "Privacy Choices");
    var h = el("div", null, "font:600 17px system-ui,sans-serif;margin-bottom:10px");
    h.textContent = "Privacy Choices";
    box.appendChild(h);
    function tick(id, words, on) {
      var lab = el("label", null, "display:flex;gap:10px;align-items:flex-start;margin:10px 0;cursor:pointer");
      var c = el("input", { type: "checkbox", id: id, checked: on }, "width:20px;height:20px;margin:0;flex:none");
      var w = el("span");
      var b = el("b"); b.textContent = words[0];
      w.appendChild(b); w.appendChild(document.createElement("br"));
      w.appendChild(document.createTextNode(words[1]));
      lab.appendChild(c); lab.appendChild(w);
      box.appendChild(lab);
      return c;
    }
    var c1 = tick("qsTelemetryCrashTick", TEXT.crash, asked() ? !!state.crash : true);
    var c2 = tick("qsTelemetryUsageTick", TEXT.usage, asked() ? !!state.usage : true);
    var n = el("div", null, "color:#4d5f5c;font-size:13px;margin:6px 0 14px");
    n.textContent = TEXT.never;
    box.appendChild(n);
    var save1 = el("button", { id: "qsTelemetrySave", type: "button" }, BTN + ";background:#0e6a60;color:#fff;float:right");
    save1.textContent = "Save";
    save1.addEventListener("click", function () { choose(c1.checked, c2.checked); shade.remove(); });
    box.appendChild(save1);
    box.appendChild(el("div", null, "clear:both"));
    shade.appendChild(box);
    document.body.appendChild(shade);
    save1.focus();
  }

  function menuRow() {
    var menu = document.getElementById("secondaryToolbarButtonContainer");
    if (menu && !document.getElementById("qsPrivacyMenu")) {
      var m = el("button", { id: "qsPrivacyMenu", type: "button", className: "toolbarButton labeled" });
      var s = document.createElement("span");
      s.textContent = "Privacy Choices";
      m.appendChild(s);
      m.addEventListener("click", function () {
        var t = document.getElementById("secondaryToolbarToggleButton") ||
          document.getElementById("secondaryToolbarToggle");
        if (t && t.getAttribute("aria-expanded") === "true") t.click();
        dialog();
      });
      menu.appendChild(m);
    }
    var more = document.querySelector("#qsMore .sheet");
    if (more && !document.getElementById("qsMorePrivacy")) {
      var a = el("button", { id: "qsMorePrivacy", type: "button", className: "item" },
        "display:flex;align-items:center;box-sizing:border-box;width:100%;min-height:48px;" +
        "padding:0 18px;border:0;border-top:1px solid #eef2f1;background:none;color:#0e6a60;" +
        "font:600 16px system-ui,sans-serif;text-align:left");
      a.textContent = "Privacy Choices";
      a.addEventListener("click", dialog);
      more.appendChild(a);
    }
  }

  function start() {
    menuRow();
    new MutationObserver(menuRow).observe(document.body, { childList: true });
    if (asked()) opened();
    else setTimeout(bar, 2500);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();

  window.QSTelemetry = { report: report, track: track, flush: flush, choose: choose,
    dialog: dialog, scrub: scrub, frames: frames, state: function () { return state; } };
})();
