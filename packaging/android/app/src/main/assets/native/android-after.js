// QuantiSheet for Android: runs right after native-bridge.js.
(function () {
  "use strict";
  if (!window.__qsAndroid || window.__qsAndroidAfter) return;
  window.__qsAndroidAfter = true;
  function mark() {
    if (document.documentElement) document.documentElement.classList.add("qsAndroid");
  }
  mark();
  document.addEventListener("DOMContentLoaded", mark, { once: true });
})();
