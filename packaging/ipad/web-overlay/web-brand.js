/* QuantiSheet on the web: the brand strip, a way home, and a way to the
 * downloads, on the first screen and in the >> menu. Plain script, no
 * inline styles or markup: the page's security policy allows files from
 * this site only. Nothing here talks to a server. */
(function () {
  "use strict";
  var HOME = "/";
  var APPS = "/#platforms";   // the download row on quantisheet.com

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
      title: "Windows, Mac, iPhone, iPad, Android and Linux downloads" },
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
      "Mac, iPhone, iPad, Android and Linux. The Windows app adds AI takeoff. "));
    var a = el("a", { id: "qsBrandMoreLink", href: APPS },
      "color:#0e6a60;font-weight:600;white-space:nowrap");
    a.textContent = "See the downloads";
    more.appendChild(a);
    var note = box.querySelector("#qsWelcomeSource");
    if (note && note.parentNode === box) box.insertBefore(more, note);
    else box.appendChild(more);
  }

  function menuRows() {
    var menu = document.getElementById("secondaryToolbarButtonContainer");
    if (!menu || document.getElementById("qsBrandMenuHome")) return !!menu;
    [["qsBrandMenuHome", "QuantiSheet home", HOME],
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

  function start() {
    var tries = 0;
    var timer = setInterval(function () {
      var ok = menuRows();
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
