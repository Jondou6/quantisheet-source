/* QuantiSheet on the web: the brand strip, a way home, and a way to the
 * downloads, on the first screen and in the >> menu. Plain script, no
 * inline styles or markup: the page's security policy allows files from
 * this site only. Nothing here talks to a server. */
(function () {
  "use strict";
  var HOME = "/";
  var APPS = "/#platforms";   // the download row on quantisheet.com
  // the Help Center on quantisheet.com (help_center/, Dec 16): Getting
  // Started and a page with a picture for each main workflow
  var HELP = "/help/";
  // Mac is coming soon (Dec 16: build 33 is still with Apple; the site says
  // so). Name it as coming soon until the Mac app ships, then put it back in
  // the list with the others.
  var PLATFORMS = "Windows, iPhone, iPad, Android and Linux downloads " +
    "(Mac coming soon)";

  function el(tag, props, css) {
    var e = document.createElement(tag);
    if (props) Object.keys(props).forEach(function (k) { e[k] = props[k]; });
    if (css) e.style.cssText = css;
    return e;
  }

  function brandStrip() {
    // a phone (under 700 px) has one toolbar, so the strip sits along the
    // top; a computer or iPad has a second row of tools over the top of the
    // screen, so the strip goes in the middle, above the title
    var phone = window.innerWidth < 700;
    var bar = el("div", { id: "qsBrandBar" }, phone
      ? "position:absolute;top:0;left:0;right:0;min-height:44px;display:flex;" +
        "align-items:center;justify-content:space-between;gap:10px;" +
        "padding:6px 14px;box-sizing:border-box;background:#fff;" +
        "border-bottom:1px solid #d6e0de;font:600 15px system-ui,sans-serif"
      : "display:flex;align-items:center;justify-content:center;gap:22px;" +
        "margin-bottom:10px;font:600 16px system-ui,sans-serif");
    var home = el("a", { id: "qsBrandHome", href: HOME,
      title: "QuantiSheet home page" },
      "display:inline-flex;align-items:center;gap:8px;color:#0e6a60;" +
      "text-decoration:none;min-height:32px");
    var logo = el("img", { src: "/img/mark.png", alt: "", width: 24, height: 24 },
      "width:24px;height:24px");
    // Christmas: no hat on the logo; it is on the first screen's "Merry
    // Christmas" line (web-qs.js QSXmas, chief, Dec 12)
    home.appendChild(logo);
    home.appendChild(document.createTextNode("QuantiSheet"));
    var apps = el("a", { id: "qsBrandApps", href: APPS,
      title: PLATFORMS },
      "display:inline-flex;align-items:center;min-height:32px;padding:0 14px;" +
      "border-radius:6px;background:#0e6a60;color:#fff;text-decoration:none;" +
      "font:600 14px system-ui,sans-serif;white-space:nowrap");
    apps.textContent = "Get the app";
    bar.appendChild(home);
    bar.appendChild(apps);
    return bar;
  }

  function decorate(box) {
    if (box.querySelector("#qsBrandBar")) return;
    box.insertBefore(brandStrip(), box.firstChild);
    // a phone's strip lies over the top of the screen: the first screen
    // starts under it when it has to scroll
    if (window.innerWidth < 700) box.style.paddingTop = "56px";
    var more = el("div", { id: "qsBrandMore" },
      "color:#4d5f5c;font-size:13px;max-width:34em");
    more.appendChild(document.createTextNode(
      "This is the browser version. QuantiSheet is also an app for Windows, " +
      "iPhone, iPad, Android and Linux, and the Mac app is coming soon. " +
      "The apps add automatic takeoff: rooms, walls, scales and AI Takeoff. "));
    var a = el("a", { id: "qsBrandMoreLink", href: APPS },
      "color:#0e6a60;font-weight:600;white-space:nowrap");
    a.textContent = "See the downloads";
    more.appendChild(a);
    more.appendChild(document.createTextNode(" \u00b7 "));
    var h = el("a", { id: "qsBrandHelp", href: HELP, title: "QuantiSheet Help Center" },
      "color:#0e6a60;font-weight:600;white-space:nowrap");
    h.textContent = "Help Center";
    more.appendChild(h);
    var note = box.querySelector("#qsWelcomeSource");
    if (note && note.parentNode === box) box.insertBefore(more, note);
    else box.appendChild(more);
  }

  function menuRows() {
    var menu = document.getElementById("secondaryToolbarButtonContainer");
    if (!menu || document.getElementById("qsBrandMenuHome")) return !!menu;
    [["qsBrandMenuHome", "QuantiSheet home", HOME],
     ["qsBrandMenuHelp", "Help Center", HELP],
     ["qsBrandMenuApps", "Get the app", APPS]].forEach(function (r) {
      var a = el("a", { id: r[0], href: r[2], className: "toolbarButton labeled" },
        "text-decoration:none");
      var t = document.createElement("span");
      t.textContent = r[1];
      a.appendChild(t);
      menu.appendChild(a);
    });
    return true;
  }

  // a phone has no >> menu: the same rows go in its own sheets, More (the
  // top bar's ...) and More tools (the bottom bar), each at the end
  // (Dec 15: on an iPhone the strip on the first screen was the only way
  // to Get the app)
  function phoneRows() {
    var rowCss = "display:flex;align-items:center;box-sizing:border-box;width:100%;" +
      "min-height:48px;padding:0 18px;border-top:1px solid #eef2f1;color:#0e6a60;" +
      "font:600 16px system-ui,sans-serif;text-decoration:none";
    var more = document.querySelector("#qsMore .sheet");
    if (more && !document.getElementById("qsMoreApps")) {
      [["qsMoreHome", "QuantiSheet home", HOME, "QuantiSheet home page"],
       ["qsMoreHelp", "Help Center", HELP, "QuantiSheet Help Center"],
       ["qsMoreApps", "Get the app", APPS,
        PLATFORMS]].forEach(function (r) {
        var a = el("a", { id: r[0], href: r[2], title: r[3], className: "item" }, rowCss);
        a.textContent = r[1];
        more.appendChild(a);
      });
    }
    var tools = document.querySelector("#qsToolSheet .sheet");
    if (tools && !document.getElementById("qsToolsApps")) {
      // after the list of tools, not in it: the phone layout counts and
      // puts back what is in the list
      var a = el("a", { id: "qsToolsApps", href: APPS,
        title: PLATFORMS }, rowCss);
      a.textContent = "Get the app";
      tools.appendChild(a);
    }
  }

  function start() {
    // the phone's More sheet is made the first time it is opened
    new MutationObserver(phoneRows).observe(document.body, { childList: true });
    phoneRows();
    var tries = 0;
    var timer = setInterval(function () {
      var ok = menuRows();
      phoneRows();
      var box = document.getElementById("qsWelcome");
      if (box) decorate(box);
      if ((ok && box) || ++tries > 120) clearInterval(timer);
    }, 250);
    // the welcome screen is made once the viewer is ready and removed when a
    // PDF opens; nothing more to do after that
  }

  // only on the website: the same build packed inside the iPhone, iPad and
  // Android apps is served from localhost (or an app:// scheme), where a
  // "Get the app" link and a home page link have nowhere to go
  if (!/^https?:$/.test(location.protocol) || location.hostname === "localhost")
    return;
  if (document.readyState === "loading")
    document.addEventListener("DOMContentLoaded", start);
  else start();
})();
