/* Help Center search: the index is in search-index.js; nothing is sent
 * anywhere. */
(function () {
  "use strict";
  var box = document.getElementById("q"), list = document.getElementById("results");
  if (!box || !list || !window.QS_HELP_INDEX) return;
  var grid = document.getElementById("grid");
  function norm(s) { return (s || "").toLowerCase().replace(/[^a-z0-9$]+/g, " "); }
  var pages = window.QS_HELP_INDEX.map(function (p) {
    return { p: p, title: norm(p.title), all: norm(p.title + " " + p.summary + " " + p.text + " " + p.words) };
  });
  function score(e, words) {
    var s = 0;
    for (var i = 0; i < words.length; i++) {
      var w = words[i], hit = false;
      if (e.title.indexOf(w) >= 0) { s += 5; hit = true; }
      var re = new RegExp("(^| )" + w.replace(/[$]/g, "\\$"), "g");
      var n = (e.all.match(re) || []).length;
      if (n) { s += 1 + Math.min(n, 4); hit = true; }
      if (!hit) return 0;
    }
    return s;
  }
  function show() {
    var words = norm(box.value).split(" ").filter(Boolean);
    list.textContent = "";
    if (grid) grid.hidden = words.length > 0;
    if (!words.length) return;
    var found = pages.map(function (e) { return [score(e, words), e.p]; })
      .filter(function (x) { return x[0] > 0; })
      .sort(function (a, b) { return b[0] - a[0]; });
    if (!found.length) {
      var li = document.createElement("li"); li.className = "none";
      li.textContent = "Nothing found for \u201c" + box.value.trim() + "\u201d. Try another word, like scale, count or export.";
      list.appendChild(li); return;
    }
    found.forEach(function (x) {
      var li = document.createElement("li"), a = document.createElement("a");
      a.href = x[1].url;
      var b = document.createElement("b"); b.textContent = x[1].title;
      var s = document.createElement("span"); s.textContent = x[1].summary;
      a.appendChild(b); a.appendChild(s); li.appendChild(a); list.appendChild(li);
    });
  }
  box.addEventListener("input", show);
  box.addEventListener("keydown", function (e) {
    if (e.key === "Enter") { var a = list.querySelector("a"); if (a) location.href = a.href; }
  });
  var q = /[?&]q=([^&]*)/.exec(location.search);
  if (q) { box.value = decodeURIComponent(q[1].replace(/\+/g, " ")); show(); }
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && document.activeElement !== box) { e.preventDefault(); box.focus(); }
  });
})();
